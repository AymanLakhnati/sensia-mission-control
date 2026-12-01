"""SQLite access: schema, connections, audit log and approval state changes."""

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.models import Approval

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, goal TEXT NOT NULL, mode TEXT NOT NULL,
    status TEXT NOT NULL, created_at TEXT NOT NULL, finished_at TEXT, category TEXT,
    input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, type TEXT NOT NULL,
    payload TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY, run_id TEXT, tool TEXT NOT NULL, args TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','approved','rejected','executed','failed')),
    result TEXT, review TEXT, created_at TEXT NOT NULL, decided_at TEXT, executed_at TEXT);
CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT, company TEXT NOT NULL, contact_name TEXT NOT NULL,
    contact_email TEXT NOT NULL UNIQUE COLLATE NOCASE, value_aed_monthly INTEGER NOT NULL,
    stage TEXT NOT NULL, score INTEGER NOT NULL, notes TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, actor TEXT NOT NULL,
    action TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL);

-- Supporting tables
CREATE TABLE IF NOT EXISTS clients (
    name TEXT PRIMARY KEY COLLATE NOCASE, domain TEXT NOT NULL, market TEXT NOT NULL,
    contact_name TEXT NOT NULL, contact_email TEXT NOT NULL, services TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kpi_daily (
    client TEXT NOT NULL COLLATE NOCASE, day TEXT NOT NULL, channel TEXT NOT NULL,
    sessions INTEGER NOT NULL, spend_aed REAL NOT NULL, conversions INTEGER NOT NULL,
    revenue_aed REAL NOT NULL, PRIMARY KEY (client, day, channel));
-- Local stand-in for email, Slack and calendar. Nothing leaves the machine.
CREATE TABLE IF NOT EXISTS outbox (
    approval_id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
    created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS eval_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, scoreboard TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cache (
    key TEXT PRIMARY KEY, value TEXT NOT NULL, stored_at REAL NOT NULL);

-- The audit log is append-only, enforced by the database itself.
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


# Set only by the eval suite, so test runs never touch real runs, approvals or metrics.
# A ContextVar follows each asyncio task and worker thread, unlike an environment variable.
_override: ContextVar[Path | None] = ContextVar("db_override", default=None)


@contextmanager
def use_database(path: Path) -> Iterator[None]:
    token = _override.set(path)
    try:
        yield
    finally:
        _override.reset(token)


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """A short-lived autocommit connection. Use transaction() to group writes."""
    conn = sqlite3.connect(_override.get() or get_settings().db_path, isolation_level=None, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """All or nothing. BEGIN IMMEDIATE takes the write lock up front."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def log_audit(
    conn: sqlite3.Connection,
    actor: str,
    action: str,
    detail: dict[str, Any],
    run_id: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO audit_log (run_id, actor, action, detail, created_at) VALUES (?,?,?,?,?)",
        (run_id, actor, action, json.dumps(detail, default=str), now()),
    )


def _to_approval(row: sqlite3.Row) -> Approval:
    data = dict(row)
    data["args"] = json.loads(data["args"])
    data["result"] = json.loads(data["result"]) if data["result"] else None
    data["review"] = json.loads(data["review"]) if data["review"] else None
    return Approval(**data)


def get_approval(approval_id: str) -> Approval | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
    return _to_approval(row) if row else None


def create_approval(
    tool: str,
    args: dict[str, Any],
    run_id: str | None = None,
    review: dict[str, Any] | None = None,
) -> Approval:
    """Put a proposed write in the human queue. Nothing is executed here."""
    approval_id = uuid.uuid4().hex
    with transaction() as conn:
        conn.execute(
            "INSERT INTO approvals (id, run_id, tool, args, review, created_at) VALUES (?,?,?,?,?,?)",
            (approval_id, run_id, tool, json.dumps(args), json.dumps(review) if review else None, now()),
        )
        log_audit(conn, "agent", "proposal.created", {"id": approval_id, "tool": tool, "args": args}, run_id)
    return get_approval(approval_id)


def decide_approval(
    approval_id: str,
    approve: bool,
    decided_by: str = "human",
    new_args: dict[str, Any] | None = None,
) -> Approval:
    """Move pending -> approved | rejected, optionally saving a human edit. Only works once."""
    status = "approved" if approve else "rejected"
    with transaction() as conn:
        row = conn.execute("SELECT args, review FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        changed = conn.execute(
            "UPDATE approvals SET status = ?, decided_at = ? WHERE id = ? AND status = 'pending'",
            (status, now(), approval_id),
        ).rowcount
        if changed != 1:
            raise ValueError(f"approval {approval_id} does not exist or is already decided")
        if new_args is not None:
            review = json.loads(row["review"]) if row["review"] else {}
            review.update(edited_by=decided_by)  # the verdict applied to the earlier text
            conn.execute(
                "UPDATE approvals SET args = ?, review = ? WHERE id = ?",
                (json.dumps(new_args), json.dumps(review), approval_id),
            )
            log_audit(conn, decided_by, "approval.edited",
                      {"id": approval_id, "before": json.loads(row["args"]), "after": new_args})
        log_audit(conn, decided_by, f"approval.{status}", {"id": approval_id})
    return get_approval(approval_id)


# --- runs and events ---


def create_run(goal: str, mode: str) -> str:
    run_id = uuid.uuid4().hex
    with connect() as conn:
        conn.execute(
            "INSERT INTO runs (id, goal, mode, status, created_at) VALUES (?,?,?,'running',?)",
            (run_id, goal, mode, now()),
        )
    return run_id


def finish_run(
    run_id: str, status: str, category: str | None,
    input_tokens: int, output_tokens: int, cost_usd: float,
) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE runs SET status = ?, category = ?, input_tokens = ?, output_tokens = ?,"
            " cost_usd = ?, finished_at = ? WHERE id = ?",
            (status, category, input_tokens, output_tokens, cost_usd, now(), run_id),
        )


def add_event(run_id: str, type_: str, agent: str, data: dict[str, Any]) -> None:
    """Every event goes to the event stream table and to the audit log."""
    payload = {"agent": agent, **data}
    with transaction() as conn:
        conn.execute(
            "INSERT INTO events (run_id, type, payload, created_at) VALUES (?,?,?,?)",
            (run_id, type_, json.dumps(payload, default=str), now()),
        )
        log_audit(conn, agent, f"event.{type_}", data, run_id)


# --- reads for the API ---


def _rows(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, params)]


def list_runs(limit: int) -> list[dict[str, Any]]:
    return _rows("SELECT * FROM runs ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,))


def get_run(run_id: str) -> dict[str, Any] | None:
    rows = _rows("SELECT * FROM runs WHERE id = ?", (run_id,))
    return rows[0] if rows else None


def get_events(run_id: str) -> list[dict[str, Any]]:
    """Stored events in the same shape as the live stream."""
    events = []
    for row in _rows("SELECT * FROM events WHERE run_id = ? ORDER BY id", (run_id,)):
        data = json.loads(row["payload"])
        agent = data.pop("agent")
        if row["type"] == "agent_thinking":
            data = {"delta": data["text"]}
        events.append({"type": row["type"], "run_id": run_id, "agent": agent, "data": data})
    return events


def list_approvals(status: str | None = None, run_id: str | None = None) -> list[Approval]:
    sql = ("SELECT * FROM approvals WHERE (?1 IS NULL OR status = ?1) AND (?2 IS NULL OR run_id = ?2)"
           " ORDER BY created_at DESC, rowid DESC")
    with connect() as conn:
        return [_to_approval(r) for r in conn.execute(sql, (status, run_id))]


def list_audit(limit: int, run_id: str | None = None) -> list[dict[str, Any]]:
    rows = _rows(
        "SELECT * FROM audit_log WHERE (?1 IS NULL OR run_id = ?1) ORDER BY id DESC LIMIT ?2",
        (run_id, limit),
    )
    return [{**r, "detail": json.loads(r["detail"])} for r in rows]


def interrupt_stale_runs() -> int:
    """A run still marked running at startup died with the previous process."""
    with connect() as conn:
        return conn.execute(
            "UPDATE runs SET status = 'failed', finished_at = ? WHERE status = 'running'", (now(),)
        ).rowcount


def save_eval_run(scoreboard: dict[str, Any]) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO eval_runs (scoreboard) VALUES (?)", (json.dumps(scoreboard),))


def list_eval_runs(limit: int = 20) -> list[dict[str, Any]]:
    """Newest first."""
    rows = _rows("SELECT scoreboard FROM eval_runs ORDER BY id DESC LIMIT ?", (limit,))
    return [json.loads(r["scoreboard"]) for r in rows]
