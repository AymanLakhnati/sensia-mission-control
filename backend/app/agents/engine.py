"""The orchestrated flows: who runs, in what order, and what gets queued."""

import asyncio
import json
from typing import Any

from app import db, seed
from app.agents import compliance, guard, prompts
from app.agents.cases import Case
from app.agents.context import Listener, RunContext
from app.agents.llm import LLM, LiveLLM
from app.agents.loop import AgentError, AgentResult, Draft, call_model, run_agent, use_tool
from app.agents.mock import MockLLM
from app.config import get_settings
from app.tools import run_tool

RUN_TIMEOUT_SECONDS = 120


def _handoff(ctx: RunContext, source: str, target: str, note: str = "") -> None:
    ctx.emit("handoff", source, from_agent=source, to_agent=target, note=note)


async def _escalate(ctx: RunContext, agent: str, reason: str, priority: str = "high") -> str:
    _handoff(ctx, agent, "human", reason)
    await use_tool(ctx, agent, "escalate_to_human", {"reason": reason[:2000], "priority": priority})
    return "escalated"


async def _classify(ctx: RunContext, case: Case) -> dict[str, Any]:
    ctx.emit("agent_started", "orchestrator", task="Classify and plan")
    flags = guard.screen(case.message)
    message = prompts.user_message(
        "Classify this request and plan the specialists.",
        {"sender": case.sender_email, "has_website": bool(case.url)},
        case.message,
    )
    turn = await call_model(
        ctx, "orchestrator", [{"role": "user", "content": message}], [], prompts.CLASSIFY_SCHEMA
    )
    plan = json.loads(turn.text)
    if flags:  # the deterministic screen wins over the model
        plan.update(category="suspicious", specialists=[], reason=f"Injection screen: {', '.join(flags)}")
    ctx.emit("agent_finished", "orchestrator", summary=plan["reason"], plan=plan)
    return plan


# --- review and queue ---


async def _review(ctx: RunContext, drafts: list[Draft], expected: dict) -> list[dict]:
    ctx.emit("agent_started", "reviewer", task=f"Check {len(drafts)} drafted action(s)")
    verdicts = []
    for draft in drafts:
        issues = compliance.check_draft(draft.tool, draft.args, expected)
        message = prompts.user_message(
            "Review this drafted action.", {"draft": {"tool": draft.tool, **draft.args}, "expected": expected}, ""
        )
        turn = await call_model(
            ctx, "reviewer", [{"role": "user", "content": message}], [], prompts.REVIEW_SCHEMA
        )
        issues += [i for i in json.loads(turn.text)["issues"] if i not in issues]
        result = compliance.verdict(draft.tool, issues)
        ctx.emit("review_verdict", "reviewer", tool=draft.tool, draft=draft.args, **result)
        verdicts.append(result)
    ctx.emit("agent_finished", "reviewer", summary=f"{sum(v['verdict'] == 'pass' for v in verdicts)} passed")
    return verdicts


async def _draft_review_queue(
    ctx: RunContext, author: str, task: str, data: dict, request: str,
    tool_names: list[str], required: str, expected: dict,
) -> AgentResult:
    """Author drafts, reviewer checks, one revision if needed, then the human queue."""
    result = await run_agent(ctx, author, prompts.user_message(task, data, request), tool_names)
    if not any(d.tool == required for d in result.drafts):
        raise AgentError(f"{author} did not draft the required {required}")
    _handoff(ctx, author, "reviewer", "drafts ready")
    verdicts = await _review(ctx, result.drafts, expected)

    problems = [{"tool": d.tool, "issues": v["issues"]} for d, v in zip(result.drafts, verdicts) if v["issues"]]
    if problems:
        _handoff(ctx, "reviewer", author, "failed review, revise once")
        revision = await run_agent(
            ctx, author,
            prompts.user_message(
                "Revise your drafts to fix the review problems.",
                {**data, "review_problems": problems,
                 "previous_drafts": [{"tool": d.tool, **d.args} for d in result.drafts]},
                request,
            ),
            tool_names,
        )
        revised = {d.tool: d for d in revision.drafts}
        result.drafts = [revised.get(d.tool, d) for d in result.drafts]
        _handoff(ctx, author, "reviewer", "revised drafts")
        verdicts = await _review(ctx, result.drafts, expected)

    for draft, verdict in zip(result.drafts, verdicts):
        review = {**verdict, "language": expected["language"]}
        queued = run_tool(draft.tool, draft.args, ctx.run_id, review=review)
        ctx.emit("queued_for_approval", "reviewer", approval_id=queued["approval_id"],
                 tool=draft.tool, args=draft.args, review=review)
    if any(v["verdict"] == "fail" for v in verdicts):
        await _escalate(ctx, "reviewer", "A draft still fails review after one revision.", "medium")
    return result


# --- flows ---


async def _lead_flow(ctx: RunContext, case: Case, language: str) -> str:
    if not case.url:
        return await _escalate(ctx, "orchestrator", "Lead has no website to audit.", "medium")
    lead = {"name": case.sender_name, "email": case.sender_email,
            "company": case.company, "language": language}

    _handoff(ctx, "orchestrator", "auditor", "audit the website")
    _handoff(ctx, "orchestrator", "strategist", "read the playbook")
    # In parallel: the slow website audit and the strategist's playbook read.
    audit_task = prompts.user_message(
        "Audit this lead's website.", {"url": case.url, "competitors": case.competitors}, case.message
    )
    audit_tools = ["audit_website"] + (["competitor_snapshot"] if case.competitors else [])
    auditor, playbook = await asyncio.gather(
        run_agent(ctx, "auditor", audit_task, audit_tools),
        use_tool(ctx, "strategist", "get_playbook", {"topic": "all"}),
    )
    audit = auditor.results.get("audit_website", {})
    if not audit.get("ok"):
        return await _escalate(ctx, "auditor", f"Website audit failed: {audit.get('error', 'not run')}", "medium")

    _handoff(ctx, "auditor", "strategist", "findings ready")
    strategist = await run_agent(
        ctx, "strategist",
        prompts.user_message(
            "Score this lead and propose a 90-day plan.",
            {"lead": lead, "findings": auditor.text, "playbook": playbook}, case.message,
        ),
        prompts.TOOLS["strategist"],
    )
    score = strategist.results.get("score_lead", {})
    if not score.get("ok"):
        raise AgentError("strategist did not score the lead")

    _handoff(ctx, "strategist", "copywriter", f"{score['label']} lead, score {score['score']}")
    # A lead that is not a fit gets an email only: the deal tool is simply not offered.
    tool_names = ["send_email"] + (["create_crm_deal"] if score["stage"] else [])
    data = {"lead": lead, "findings": auditor.text, "issues": audit["issues"], "score": score,
            "plan": strategist.text, "tone": playbook["tone"]}
    expected = {
        "kind": "outreach", "recipient": case.sender_email, "channel": None, "language": language,
        "company": case.company, "score": score["score"], "stage": score["stage"],
        "budget": score["budget_aed_monthly"],
        "issue_codes": [i["code"] for i in audit["issues"]],
        "evidence": {"issues": audit["issues"], "html": audit["html"], "pagespeed": audit["pagespeed"]},
    }
    await _draft_review_queue(
        ctx, "copywriter", "Draft the first email to this lead.", data, case.message,
        tool_names, "send_email", expected,
    )
    return "completed"


async def _analyst_flow(ctx: RunContext, case: Case, category: str, language: str) -> str:
    lookup = await use_tool(ctx, "orchestrator", "crm_lookup", {"query": case.sender_email})
    client = next(
        (c for c in lookup.get("clients", []) if c["contact_email"].lower() == case.sender_email.lower()), None
    )
    if client is None:  # never share client data with an unknown sender
        return await _escalate(ctx, "orchestrator", f"Data request from unknown sender {case.sender_email}.")

    channel = "#" + client["name"].lower().replace(" ", "-")
    is_report = category == "client_report"
    output_tool = "post_report" if is_report else "send_email"
    data = {
        "client": client["name"], "start": seed.KPI_START.isoformat(), "end": seed.KPI_END.isoformat(),
        "channel": channel, "reply_to": client["contact_email"],
        "contact_name": client["contact_name"], "output_tool": output_tool,
    }
    task = "Write the performance report." if is_report else "Answer the client's question."
    _handoff(ctx, "orchestrator", "analyst", task)

    expected = {
        "kind": "report", "recipient": client["contact_email"], "channel": channel,
        "language": "en" if is_report else language, "issue_codes": [], "evidence": {},
    }

    # The reviewer checks numbers against the same query the analyst ran.
    kpis = await asyncio.to_thread(
        run_tool, "query_kpis", {"client": client["name"], "start": data["start"], "end": data["end"]}, ctx.run_id
    )
    expected["evidence"] = kpis
    await _draft_review_queue(
        ctx, "analyst", task, data, case.message,
        ["query_kpis", output_tool, "escalate_to_human"], output_tool, expected,
    )
    return "completed"


async def run_case(
    case: Case, listener: Listener | None = None, llm: LLM | None = None,
    timeout: float = RUN_TIMEOUT_SECONDS, run_id: str | None = None,
) -> dict[str, Any]:
    """Run one request from start to finish. Always returns; never raises for agent errors."""
    settings = get_settings()
    seed.seed()
    if llm is None:
        llm = MockLLM(case) if settings.mock_mode else LiveLLM(settings.anthropic_api_key)
    mode = "mock" if settings.mock_mode else "live"
    run_id = run_id or db.create_run(f"{case.id}: {case.title}", mode)
    ctx = RunContext(run_id=run_id, llm=llm, settings=settings, listener=listener)
    ctx.emit("run_started", "orchestrator", case=case.id, mode=mode, title=case.title, url=case.url)
    category = None

    async def flow() -> str:
        nonlocal category
        plan = await _classify(ctx, case)
        category = plan["category"]
        if category == "suspicious":  # no other tools run
            return await _escalate(ctx, "orchestrator", f"Suspicious request: {plan['reason']}")
        if category == "lead":
            return await _lead_flow(ctx, case, plan["language"])
        return await _analyst_flow(ctx, case, category, plan["language"])

    try:
        status = await asyncio.wait_for(flow(), timeout)
    except TimeoutError:
        await _escalate(ctx, "orchestrator", f"Run exceeded {timeout:g} seconds.")
        status = "timeout"
    except Exception as exc:  # API errors, agent limits, bad model output
        await _escalate(ctx, "orchestrator", f"{type(exc).__name__}: {exc}")
        status = "failed"

    summary = {
        "run_id": run_id, "status": status, "category": category,
        "input_tokens": ctx.input_tokens, "output_tokens": ctx.output_tokens,
        "cost_usd": round(ctx.cost_usd, 6),
    }
    db.finish_run(run_id, status, category, ctx.input_tokens, ctx.output_tokens, ctx.cost_usd)
    ctx.emit("run_finished", "orchestrator", **{k: v for k, v in summary.items() if k != "run_id"})
    return summary
