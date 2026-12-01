"""SQLite access: schema, connections, audit log and approval state changes."""

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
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
CREATE TABLE IF NOT EXISTS cache (
    key TEXT PRIMARY KEY, value TEXT NOT NULL, stored_at REAL NOT NULL);

-- The audit log is append-only, enforced by the database itself.
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """A short-lived autocommit connection. Use transaction() to group writes."""
    conn = sqlite3.connect(get_settings().db_path, isolation_level=None, timeout=10)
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


def decide_approval(approval_id: str, approve: bool, decided_by: str = "human") -> Approval:
    """Move pending -> approved | rejected. Only works once."""
    status = "approved" if approve else "rejected"
    with transaction() as conn:
        changed = conn.execute(
            "UPDATE approvals SET status = ?, decided_at = ? WHERE id = ? AND status = 'pending'",
            (status, now(), approval_id),
        ).rowcount
        if changed != 1:
            raise ValueError(f"approval {approval_id} does not exist or is already decided")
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
