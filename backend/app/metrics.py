"""Operational metrics, computed from the database on every request."""

from datetime import datetime
from typing import Any

from app import db

# Assumed manual effort per request, in minutes. These are assumptions, not measurements.
MANUAL_MINUTES = {"lead": 20, "client_report": 60, "client_question": 60}
# Share of that time saved: the agents finish it, or a person still has to take over.
SAVED_SHARE = {"completed": 0.85, "escalated": 0.50}

ASSUMPTIONS = [
    "Manual effort: 20 minutes per lead, 60 minutes per report or client question.",
    "A completed run saves 85% of that time; an escalated run saves 50%.",
    "Failed, timed-out and suspicious runs count as zero.",
    "Estimates, not measurements. Review and approval time is inside the unsaved share.",
]


def hours_saved(runs: list[dict[str, Any]]) -> float:
    minutes = sum(
        MANUAL_MINUTES.get(r["category"], 0) * SAVED_SHARE.get(r["status"], 0) for r in runs
    )
    return round(minutes / 60, 2)


def _seconds(run: dict[str, Any]) -> float:
    delta = datetime.fromisoformat(run["finished_at"]) - datetime.fromisoformat(run["created_at"])
    return delta.total_seconds()


def _is_today(run: dict[str, Any]) -> bool:
    """Today in the server's local time zone."""
    return datetime.fromisoformat(run["created_at"]).astimezone().date() == datetime.now().astimezone().date()


def _counts(conn, sql: str) -> dict[str, int]:
    return {row[0]: row[1] for row in conn.execute(sql)}


def collect() -> dict[str, Any]:
    with db.connect() as conn:
        runs = [dict(r) for r in conn.execute("SELECT * FROM runs")]
        events = _counts(conn, "SELECT type, COUNT(*) FROM events GROUP BY type")
        approvals = _counts(conn, "SELECT status, COUNT(*) FROM approvals GROUP BY status")
    finished = [r for r in runs if r["finished_at"]]
    statuses = ("pending", "approved", "rejected", "executed", "failed")
    last_eval = db.cache_get("eval:latest")
    today = [r for r in runs if _is_today(r)]
    return {
        "runs": {
            "total": len(runs),
            "by_status": {s: sum(r["status"] == s for r in runs)
                          for s in ("running", "completed", "escalated", "failed", "timeout")},
        },
        "tool_calls": events.get("tool_call", 0),
        "approvals": {status: approvals.get(status, 0) for status in statuses},
        "escalations": events.get("escalated", 0),
        "eval_pass_rate": last_eval["pass_rate"] if last_eval else None,
        "avg_latency_seconds": round(sum(map(_seconds, finished)) / len(finished), 2) if finished else None,
        "tokens": {"input": sum(r["input_tokens"] for r in runs),
                   "output": sum(r["output_tokens"] for r in runs)},
        "est_cost_usd": round(sum(r["cost_usd"] for r in runs), 4),
        "est_hours_saved": hours_saved(runs),
        "runs_today": len(today),
        "est_cost_today_usd": round(sum(r["cost_usd"] for r in today), 4),
        "assumptions": ASSUMPTIONS,
    }
