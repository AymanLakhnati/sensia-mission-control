"""The one interface both brains implement, and the live Claude version of it."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic

# Models that support server-side retry on another model after a safety refusal.
FALLBACK_MODELS = {"claude-sonnet-5-5", "claude-opus-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 8000


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass
class Turn:
    """One model response."""

    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    content: list[Any] = field(default_factory=list)  # appended to history unchanged
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    stop_reason: str = "end_turn"


OnDelta = Callable[[str], None]


class LLM(Protocol):
    async def turn(
        self,
        *,
        agent: str,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_delta: OnDelta,
        schema: dict[str, Any] | None = None,
    ) -> Turn: ...


class LiveLLM:
    """Claude through the official SDK, always streaming."""

    def __init__(self, api_key: str, client: Any = None):
        self.client = client or anthropic.AsyncAnthropic(api_key=api_key, timeout=60.0)

    async def turn(self, *, agent, model, system, messages, tools, on_delta, schema=None) -> Turn:
        # Low effort keeps a multi-agent run inside the time limit.
        output_config: dict[str, Any] = {"effort": "low"}
        if schema:
            # Structured output: the 5.5 models reject forced tool_choice.
            output_config["format"] = {"type": "json_schema", "schema": schema}
        params: dict[str, Any] = {
            "model": model,
            "max_tokens": MAX_TOKENS,
            "system": system,
            "messages": messages,
            "output_config": output_config,
        }
        if tools:
            params["tools"] = tools
        if model in FALLBACK_MODELS:
            # Summarised thinking gives the UI something to stream before tool calls.
            params["thinking"] = {"type": "adaptive", "display": "summarized"}
            params["betas"] = [FALLBACK_BETA]
            params["fallbacks"] = "default"

        async with self.client.beta.messages.stream(**params) as stream:
            async for event in stream:
                if event.type == "content_block_delta":
                    # With a schema the text is machine-readable JSON, not something to show.
                    if event.delta.type == "text_delta" and not schema:
                        on_delta(event.delta.text)
                    elif event.delta.type == "thinking_delta":
                        on_delta(event.delta.thinking)
            message = await stream.get_final_message()

        usage = message.usage
        return Turn(
            text="".join(b.text for b in message.content if b.type == "text"),
            tool_calls=[ToolCall(b.id, b.name, b.input) for b in message.content if b.type == "tool_use"],
            content=message.content,
            input_tokens=usage.input_tokens
            + (usage.cache_creation_input_tokens or 0)
            + (usage.cache_read_input_tokens or 0),
            output_tokens=usage.output_tokens,
            model=message.model,
            stop_reason=message.stop_reason,
        )
