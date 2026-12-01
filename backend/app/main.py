"""The HTTP API. Run: uvicorn app.main:app --port 8000

There is no authentication: this is a local demo. The approver name is self-declared.
"""

import dataclasses
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from sse_starlette.sse import EventSourceResponse

from app import db, evals, kpis, metrics, runner, seed
from app.agents.cases import CASES, custom_case
from app.config import get_settings
from app.models import ApprovalStatus, AuditWebsiteArgs, Decision, RunRequest
from app.tools import TOOLS, execute_write, run_tool


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed.seed()
    db.interrupt_stale_runs()
    yield
    await runner.shutdown()


app = FastAPI(title="Sensia Mission Control", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    settings = get_settings()
    return {"mode": "mock" if settings.mock_mode else "live",
            "model": settings.model, "fast_model": settings.fast_model}


@app.get("/api/cases")
def cases() -> dict:
    return {
        "disclaimer": seed.DISCLAIMER,
        "cases": [
            {"id": c.id, "title": c.title, "language": c.language, "text": c.message,
             "sender_name": c.sender_name, "sender_email": c.sender_email, "company": c.company,
             "url": c.url, "url_editable": c.url is not None}
            for c in CASES.values()
        ],
    }


# --- runs ---


@app.post("/api/runs", status_code=202)
async def create_run(request: RunRequest) -> dict:
    if request.case_id:
        case = CASES.get(request.case_id)
        if case is None:
            raise HTTPException(404, f"unknown case '{request.case_id}'")
        changes = {}
        if request.url and case.url:
            changes["url"] = request.url
        if request.competitors:
            changes["competitors"] = request.competitors
        case = dataclasses.replace(case, **changes)
    else:
        case = custom_case(
            request.text, request.url, request.competitors,
            request.sender_name, request.sender_email, request.company,
        )
    return {"run_id": runner.start(case)}


@app.get("/api/runs")
def list_runs(limit: int = Query(20, ge=1, le=200)) -> list[dict]:
    return db.list_runs(limit)


def _require_run(run_id: str) -> dict:
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(404, "unknown run")
    return run


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict:
    run = _require_run(run_id)
    return {**run, "events": db.get_events(run_id), "approvals": db.list_approvals(run_id=run_id)}


@app.get("/api/runs/{run_id}/stream")
async def stream_run(run_id: str) -> EventSourceResponse:
    """Past events, then live ones. Clients should close on run_finished."""
    _require_run(run_id)

    async def messages():
        async for event in runner.events(run_id):
            yield {"event": event["type"], "data": json.dumps(event, ensure_ascii=False, default=str)}

    return EventSourceResponse(messages())


@app.post("/api/audit-website")
def audit_website(request: AuditWebsiteArgs) -> dict:
    """Audit only: no agents, no drafts. Same SSRF-guarded read tool the auditor uses."""
    return run_tool("audit_website", request.model_dump())


# --- approvals ---


@app.get("/api/approvals")
def list_approvals(status: ApprovalStatus | None = None) -> list[dict]:
    return [a.model_dump() for a in db.list_approvals(status)]


def _ignore(approval_id: str, decision: Decision) -> HTTPException:
    """A decision on something already decided changes nothing, but is recorded."""
    current = db.get_approval(approval_id)
    with db.connect() as conn:
        db.log_audit(conn, decision.approver, "approval.ignored",
                     {"id": approval_id, "attempted": decision.decision, "status": current.status},
                     current.run_id)
    return HTTPException(409, f"already {current.status}; this decision was ignored")


@app.post("/api/approvals/{approval_id}/decision")
def decide(approval_id: str, decision: Decision) -> dict:
    approval = db.get_approval(approval_id)
    if approval is None:
        raise HTTPException(404, "unknown approval")
    if approval.status != "pending":
        raise _ignore(approval_id, decision)

    new_args = None
    if decision.edited_body is not None and decision.edited_body != approval.args.get("body"):
        if "body" not in approval.args:
            raise HTTPException(422, f"{approval.tool} has no body to edit")
        try:
            model = TOOLS[approval.tool].args_model
            new_args = model.model_validate({**approval.args, "body": decision.edited_body}).model_dump(mode="json")
        except ValidationError as exc:
            raise HTTPException(422, exc.errors()[0]["msg"]) from exc

    try:
        decided = db.decide_approval(approval_id, decision.decision == "approve", decision.approver, new_args)
    except ValueError:  # someone else decided between the check and the update
        raise _ignore(approval_id, decision) from None
    if decided.status == "approved":
        execute_write(decided)
    return db.get_approval(approval_id).model_dump()


# --- reporting ---


@app.get("/api/metrics")
def get_metrics() -> dict:
    return metrics.collect()


@app.get("/api/kpis")
def get_kpis(client: str = "Atlas Home") -> dict:
    report = kpis.query_kpis(client, seed.KPI_START, seed.KPI_END)
    if not report["ok"]:
        raise HTTPException(404, report["error"])
    return {
        **report,
        "series": kpis.channel_series(client),
        "annotations": [{"date": seed.BLACK_FRIDAY.isoformat(), "label": "Black Friday"}],
        "disclaimer": seed.DISCLAIMER,
    }


@app.get("/api/evals")
def eval_status() -> dict:
    """Progress of a running suite, the latest scoreboard and past suite runs."""
    history = db.list_eval_runs(20)
    return {
        "running": evals.state["running"],
        "progress": evals.state["progress"],
        "latest": history[0] if history else None,
        "history": [{k: v for k, v in run.items() if k != "results"} for run in history],
        "cases": [{"case_id": c, "title": CASES[c].title, "rules": r} for c, r in evals.RULES.items()],
    }


@app.post("/api/evals/run")
async def run_evals() -> dict:
    try:
        return await evals.run_suite()
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/audit")
def audit_log(limit: int = Query(100, ge=1, le=5000), run_id: str | None = None) -> list[dict]:
    return db.list_audit(limit, run_id)
