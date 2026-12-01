"""The tool-use loop every agent runs on."""

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from app.agents import prompts
from app.agents.context import RunContext
from app.agents.llm import ToolCall, Turn
from app.tools import TOOLS, run_tool

MAX_STEPS = 6  # model turns per agent
MAX_REPEATS = 2  # the same call this many times beyond the first stops the agent


class AgentError(RuntimeError):
    """The agent could not finish safely; a human should look."""


@dataclass
class Draft:
    tool: str
    args: dict[str, Any]


@dataclass
class AgentResult:
    text: str = ""
    results: dict[str, dict] = field(default_factory=dict)  # tool name -> last result
    drafts: list[Draft] = field(default_factory=list)


async def call_model(ctx: RunContext, agent: str, messages: list, tools: list, schema=None) -> Turn:
    settings = ctx.settings
    streamed: list[str] = []

    def on_delta(text: str) -> None:
        streamed.append(text)
        ctx.delta(agent, text)

    turn = await ctx.llm.turn(
        agent=agent,
        model=settings.fast_model if agent in prompts.FAST_AGENTS else settings.model,
        system=prompts.system_for(agent),
        messages=messages,
        tools=tools,
        on_delta=on_delta,
        schema=schema,
    )
    ctx.count(turn)
    ctx.store_thinking(agent, "".join(streamed))
    if turn.stop_reason in ("refusal", "max_tokens"):
        raise AgentError(f"{agent}: the model stopped with '{turn.stop_reason}'")
    return turn


async def use_tool(ctx: RunContext, agent: str, name: str, args: dict) -> dict:
    """Run a read or escalate tool in a worker thread, with events."""
    ctx.emit("tool_call", agent, tool=name, args=args)
    try:
        result = await asyncio.to_thread(run_tool, name, args, ctx.run_id)
    except Exception as exc:
        result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    ctx.emit("tool_result", agent, tool=name, result=result)
    if name == "escalate_to_human" and result.get("ok"):
        ctx.emit("escalated", agent, reason=result["reason"], priority=result["priority"])
    return result


def _draft(ctx: RunContext, agent: str, call: ToolCall, out: AgentResult) -> dict:
    """Write tools are held as drafts until the reviewer has seen them."""
    ctx.emit("tool_call", agent, tool=call.name, args=call.args)
    try:
        args = TOOLS[call.name].args_model.model_validate(call.args).model_dump(mode="json")
        out.drafts = [d for d in out.drafts if d.tool != call.name] + [Draft(call.name, args)]
        result = {"ok": True, "status": "drafted, awaiting compliance review"}
    except ValidationError as exc:
        result = {"ok": False, "error": "invalid arguments",
                  "details": [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]}
    ctx.emit("tool_result", agent, tool=call.name, result=result)
    return result


async def run_agent(ctx: RunContext, agent: str, task: str, tool_names: list[str]) -> AgentResult:
    ctx.emit("agent_started", agent, task=task.split("\n")[0])
    tools = [TOOLS[name].schema for name in tool_names]
    messages: list[dict] = [{"role": "user", "content": task}]
    seen: dict[str, int] = {}
    out = AgentResult()

    for _ in range(MAX_STEPS):
        turn = await call_model(ctx, agent, messages, tools)
        messages.append({"role": "assistant", "content": turn.content})
        if not turn.tool_calls:
            out.text = turn.text
            ctx.emit("agent_finished", agent, summary=out.text)
            return out

        async def handle(call: ToolCall) -> dict:
            key = f"{call.name}:{json.dumps(call.args, sort_keys=True)}"
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > MAX_REPEATS:
                raise AgentError(f"{agent}: stuck repeating {call.name}")
            if call.name not in tool_names:
                result = {"ok": False, "error": f"'{call.name}' is not available to you"}
            elif seen[key] > 1:
                result = {"ok": False, "error": "you already made this exact call; use its result"}
            elif TOOLS[call.name].risk == "write":
                result = _draft(ctx, agent, call, out)
            else:
                result = await use_tool(ctx, agent, call.name, call.args)
                out.results[call.name] = result
            return {
                "type": "tool_result",
                "tool_use_id": call.id,
                "content": json.dumps(result, ensure_ascii=False, default=str),
                "is_error": result.get("ok") is False,
            }

        # All results of one turn go back together, in one user message.
        messages.append({"role": "user", "content": await asyncio.gather(*map(handle, turn.tool_calls))})

    raise AgentError(f"{agent}: no answer after {MAX_STEPS} steps")
