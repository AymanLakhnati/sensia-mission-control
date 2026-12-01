import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import db
from app.tools import TOOLS, execute_write, run_tool

DEAL = {
    "company": "Cedar & Co (invented)", "contact_name": "Sam Rivers",
    "contact_email": "sam@cedar.example", "value_aed_monthly": 12000,
    "stage": "Discovery call", "score": 80,
}


def count(table: str) -> int:
    with db.connect() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def propose(name: str, args: dict, approve: bool = True):
    approval_id = run_tool(name, args)["approval_id"]
    return db.decide_approval(approval_id, approve)


@pytest.mark.parametrize("name,args", [
    ("create_crm_deal", {**DEAL, "contact_email": "not-an-email"}),
    ("create_crm_deal", {**DEAL, "score": 101}),
    ("create_crm_deal", {**DEAL, "surprise": 1}),
    ("send_email", {"to": "a@b.example"}),
    ("query_kpis", {"client": "Atlas Home", "start": "2026-11-30", "end": "2026-11-01"}),
    ("competitor_snapshot", {"urls": ["a.com", "b.com", "c.com"]}),
    ("escalate_to_human", {"reason": "something odd", "priority": "urgent"}),
])
def test_validation_errors(name, args):
    result = run_tool(name, args)
    assert result["ok"] is False and result["details"]
    assert count("approvals") == 0


def test_every_tool_has_a_schema():
    assert len(TOOLS) == 10
    for tool in TOOLS.values():
        assert tool.schema["input_schema"]["type"] == "object"


def test_write_tool_only_proposes():
    result = run_tool("create_crm_deal", DEAL)
    assert result["status"] == "pending_approval"
    assert count("deals") == 0


def test_cannot_execute_without_approval():
    pending = db.get_approval(run_tool("create_crm_deal", DEAL)["approval_id"])
    # Faking the status on the object does not help: the database row is checked.
    with pytest.raises(PermissionError):
        execute_write(pending.model_copy(update={"status": "approved"}))
    rejected = db.decide_approval(pending.id, approve=False)
    with pytest.raises(PermissionError):
        execute_write(rejected)
    with pytest.raises(ValueError):
        db.decide_approval(pending.id, approve=True)  # rejection is final
    assert count("deals") == 0


def test_execute_is_idempotent():
    approval = propose("send_email", {"to": "a@b.example", "subject": "Hi", "body": "Hello"})
    first = execute_write(approval)
    assert execute_write(approval) == first
    assert count("outbox") == 1
    assert db.get_approval(approval.id).status == "executed"


def test_concurrent_execution_writes_once():
    approval = propose("send_email", {"to": "a@b.example", "subject": "Hi", "body": "Hello"})
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: execute_write(approval), range(8)))
    assert count("outbox") == 1
    assert all(r == results[0] for r in results)


def test_duplicate_deal_is_skipped():
    assert execute_write(propose("create_crm_deal", DEAL))["status"] == "created"
    again = {**DEAL, "contact_email": "SAM@cedar.example"}
    assert execute_write(propose("create_crm_deal", again))["status"] == "skipped: duplicate"
    assert count("deals") == 1


def test_failed_write_is_terminal(monkeypatch):
    approval = propose("create_crm_deal", DEAL)
    with db.connect() as conn:
        conn.execute("DROP TABLE deals")
    assert execute_write(approval)["status"] == "failed"
    db.init_db()
    assert execute_write(approval)["status"] == "failed"  # no silent retry
    assert count("deals") == 0


def test_audit_log_is_append_only():
    execute_write(propose("create_crm_deal", DEAL))
    with db.connect() as conn:
        actions = [r[0] for r in conn.execute("SELECT action FROM audit_log ORDER BY id")]
        assert actions == ["proposal.created", "approval.approved", "approval.executed"]
        for sql in ("DELETE FROM audit_log", "UPDATE audit_log SET actor = 'x'"):
            with pytest.raises(sqlite3.DatabaseError):
                conn.execute(sql)


def test_crm_lookup_finds_existing_client():
    result = run_tool("crm_lookup", {"query": "atlas"})
    assert result["clients"][0]["name"] == "Atlas Home"
