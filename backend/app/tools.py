"""Tool registry, the approval gate and the only code that performs writes.

run_tool()      is what agents call. Read and escalate tools run; write tools
                only create a pending approval.
execute_write() performs an approved write exactly once.
"""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app import audit, db, kpis, models
from app.seed import AED_PER_UNIT, PLAYBOOK


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    risk: models.Risk
    args_model: type[models.ToolArgs]
    # read/escalate: fn(args). write: fn(conn, approval_id, args), called only by execute_write.
    fn: Callable[..., dict[str, Any]]

    @property
    def schema(self) -> dict[str, Any]:
        """The shape the Anthropic API expects for a tool definition."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.args_model.model_json_schema(),
        }


# --- read tools ---


def _audit_website(args: models.AuditWebsiteArgs) -> dict[str, Any]:
    return audit.audit_website(args.url)


def _crm_lookup(args: models.CrmLookupArgs) -> dict[str, Any]:
    like = f"%{args.query}%"
    with db.connect() as conn:
        clients = conn.execute(
            "SELECT * FROM clients WHERE name LIKE ? OR domain LIKE ? OR contact_email LIKE ?",
            (like, like, like),
        ).fetchall()
        deals = conn.execute(
            "SELECT * FROM deals WHERE company LIKE ? OR contact_email LIKE ?", (like, like)
        ).fetchall()
    return {
        "ok": True,
        "clients": [{**dict(c), "services": json.loads(c["services"])} for c in clients],
        "deals": [dict(d) for d in deals],
    }


def _get_playbook(args: models.GetPlaybookArgs) -> dict[str, Any]:
    chosen = PLAYBOOK if args.topic == "all" else {args.topic: PLAYBOOK[args.topic]}
    return {"ok": True, **chosen}


def _score_lead(args: models.ScoreLeadArgs) -> dict[str, Any]:
    """Apply the playbook's points in Python, so the arithmetic is never a model's guess."""
    rules = PLAYBOOK["qualification"]
    stated = args.budget_monthly
    budget = None if stated is None else round(stated * AED_PER_UNIT[args.currency])
    tier = None if budget is None else next(t for t in rules["budget_aed_monthly"] if budget >= t["min"])
    label = "Budget not stated" if budget is None else f"Budget {args.currency} {stated:,}/month"
    if budget is not None and args.currency != "AED":
        label += f" (about AED {budget:,} at a fixed demo rate)"
    most = max(t["points"] for t in rules["budget_aed_monthly"])
    breakdown = [{"criterion": label, "points": tier["points"] if tier else 0, "max": most}]
    for signal, points in rules["signals"].items():
        earned = points if getattr(args, signal) else 0
        breakdown.append({"criterion": signal.replace("_", " "), "points": earned, "max": points})
    score = sum(item["points"] for item in breakdown)
    fit = not (tier and "outcome" in tier)
    band = next(s for s in rules["stages"] if score >= s["min_score"])
    return {
        "ok": True,
        "score": score,
        "breakdown": breakdown,
        "fit": fit,
        "label": band["label"] if fit else "nurture",
        "stage": band["stage"] if fit else None,  # None: nurture email only, no deal
        "budget_aed_monthly": budget,
    }


def _query_kpis(args: models.QueryKpisArgs) -> dict[str, Any]:
    return kpis.query_kpis(args.client, args.start, args.end)


def _competitor_snapshot(args: models.CompetitorSnapshotArgs) -> dict[str, Any]:
    snapshots = []
    for url in args.urls:
        url = url if "://" in url else f"https://{url}"
        try:
            page = audit.net.safe_get(url)
            facts = audit.parse_html(page.text, page.url)
            snapshots.append(
                {"url": page.url, "ok": page.status < 400, "status": page.status,
                 "title": facts["title"], "meta_description": facts["meta_description"],
                 "platform": facts["platform"], "response_ms": page.elapsed_ms}
            )
        except Exception as exc:  # one bad competitor must not sink the other
            snapshots.append({"url": url, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
    return {"ok": True, "competitors": snapshots}


# --- write tools (reached only through execute_write) ---


def _create_crm_deal(conn: sqlite3.Connection, approval_id: str, args: models.CreateCrmDealArgs) -> dict:
    cursor = conn.execute(
        "INSERT INTO deals (company, contact_name, contact_email, value_aed_monthly, stage,"
        " score, notes, created_at) VALUES (?,?,?,?,?,?,?,?)"
        " ON CONFLICT(contact_email) DO NOTHING",
        (args.company, args.contact_name, args.contact_email, args.value_aed_monthly,
         args.stage, args.score, args.notes, db.now()),
    )
    if cursor.rowcount == 0:
        return {"status": "skipped: duplicate", "contact_email": args.contact_email}
    return {"status": "created", "deal_id": cursor.lastrowid}


def _to_outbox(kind: str, done: str) -> Callable[..., dict]:
    def write(conn: sqlite3.Connection, approval_id: str, args: models.ToolArgs) -> dict:
        conn.execute(
            "INSERT INTO outbox (approval_id, kind, payload, created_at) VALUES (?,?,?,?)",
            (approval_id, kind, args.model_dump_json(), db.now()),
        )
        return {"status": done}

    return write


# --- escalation ---


def _escalate(args: models.EscalateArgs) -> dict[str, Any]:
    # The audit entry written by run_tool is the record of the escalation.
    return {"ok": True, "escalated": True, "priority": args.priority, "reason": args.reason}


TOOLS: dict[str, Tool] = {
    tool.name: tool
    for tool in (
        Tool("audit_website", "Audit a public web page: SEO, quality, platform and PageSpeed.",
             "read", models.AuditWebsiteArgs, _audit_website),
        Tool("crm_lookup", "Search existing clients and deals.",
             "read", models.CrmLookupArgs, _crm_lookup),
        Tool("get_playbook", "Read the sales playbook: qualification, services, tone.",
             "read", models.GetPlaybookArgs, _get_playbook),
        Tool("score_lead", "Score a lead with the playbook. Report the signals; Python adds the points.",
             "read", models.ScoreLeadArgs, _score_lead),
        Tool("query_kpis", "Client KPIs with CPA, ROAS, week-over-week and anomalies.",
             "read", models.QueryKpisArgs, _query_kpis),
        Tool("competitor_snapshot", "Compare title, meta and speed of up to 2 competitor homepages.",
             "read", models.CompetitorSnapshotArgs, _competitor_snapshot),
        Tool("create_crm_deal", "Propose a new CRM deal (needs human approval).",
             "write", models.CreateCrmDealArgs, _create_crm_deal),
        Tool("send_email", "Propose an email (needs human approval).",
             "write", models.SendEmailArgs, _to_outbox("email", "sent (recorded locally)")),
        Tool("post_report", "Propose a Slack-style report (needs human approval).",
             "write", models.PostReportArgs, _to_outbox("report", "posted (recorded locally)")),
        Tool("schedule_followup", "Propose a follow-up reminder (needs human approval).",
             "write", models.ScheduleFollowupArgs, _to_outbox("followup", "scheduled")),
        Tool("escalate_to_human", "Hand a problem to a person.",
             "escalate", models.EscalateArgs, _escalate),
    )
}


def run_tool(
    name: str,
    raw_args: dict[str, Any],
    run_id: str | None = None,
    review: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The agents' only entry point. Bad input is returned as data so they can retry."""
    tool = TOOLS.get(name)
    if tool is None:
        return {"ok": False, "error": f"unknown tool '{name}'"}
    try:
        args = tool.args_model.model_validate(raw_args)
    except ValidationError as exc:
        errors = [f"{'.'.join(map(str, e['loc'])) or 'args'}: {e['msg']}" for e in exc.errors()]
        return {"ok": False, "error": "invalid arguments", "details": errors}

    if tool.risk == "write":
        approval = db.create_approval(name, args.model_dump(mode="json"), run_id, review)
        return {"ok": True, "status": "pending_approval", "approval_id": approval.id}

    result = tool.fn(args)
    with db.connect() as conn:
        db.log_audit(
            conn, "agent", f"tool.{tool.risk}",
            {"tool": name, "args": args.model_dump(mode="json"), "ok": result.get("ok", True)},
            run_id,
        )
    return result


def _finish(conn: sqlite3.Connection, approval_id: str, status: str, result: dict) -> None:
    conn.execute(
        "UPDATE approvals SET status = ?, result = ?, executed_at = ? WHERE id = ?",
        (status, json.dumps(result), db.now(), approval_id),
    )
    db.log_audit(conn, "executor", f"approval.{status}", {"id": approval_id, "result": result})


def execute_write(approval: models.Approval) -> dict[str, Any]:
    """Perform an approved write exactly once.

    The stored row is trusted, not the object passed in. The write and the status
    change share one transaction, so both happen or neither does. Calling again
    returns the stored result without writing.
    """
    try:
        with db.transaction() as conn:
            row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval.id,)).fetchone()
            if row is None:
                raise PermissionError("unknown approval")
            if row["status"] in ("executed", "failed"):
                return json.loads(row["result"])
            if row["status"] != "approved":
                raise PermissionError(f"cannot execute a {row['status']} approval")
            tool = TOOLS[row["tool"]]
            if tool.risk != "write":
                raise PermissionError(f"'{tool.name}' is not a write tool")
            args = tool.args_model.model_validate_json(row["args"])
            result = tool.fn(conn, approval.id, args)
            _finish(conn, approval.id, "executed", result)
            return result
    except PermissionError:
        raise
    except Exception as exc:
        # The failed write was rolled back; record the failure, which is terminal.
        result = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
        with db.transaction() as conn:
            still_approved = conn.execute(
                "SELECT 1 FROM approvals WHERE id = ? AND status = 'approved'", (approval.id,)
            ).fetchone()
            if still_approved:
                _finish(conn, approval.id, "failed", result)
        return result
