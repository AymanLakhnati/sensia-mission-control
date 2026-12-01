import asyncio
import json
from types import SimpleNamespace

import pytest
import respx

from app import db, pagespeed
from app.agents import compliance, guard
from app.agents.cases import CASES
from app.agents.engine import run_case
from app.agents.llm import LiveLLM, ToolCall, Turn
from app.agents.mock import MockLLM


@pytest.fixture(autouse=True)
def fast_mock(monkeypatch):
    monkeypatch.setenv("MOCK_DELAY_SCALE", "0")


@pytest.fixture
def web():
    """A fake website and a rate-limited PageSpeed."""
    with respx.mock(assert_all_called=False) as router:
        router.get("https://example.com").respond(200, text="<html lang='en'><title>Shop</title></html>")
        router.get(url__startswith="https://example.com/").respond(404)
        router.get(url__startswith=pagespeed.API_URL).respond(429)
        yield router


def run(case_id: str, **kwargs):
    events: list[dict] = []
    summary = asyncio.run(run_case(CASES[case_id], listener=events.append, **kwargs))
    return summary, events


def of(events, type_):
    return [e["data"] for e in events if e["type"] == type_]


def approvals():
    with db.connect() as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM approvals ORDER BY rowid")]
    return [db.get_approval(i) for i in ids]


def table_count(name):
    with db.connect() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]


def test_hot_lead_is_revised_then_queued_but_not_executed(web):
    summary, events = run("lead-hot")
    assert summary["status"] == "completed"
    assert [v["verdict"] for v in of(events, "review_verdict")] == ["fail", "pass", "pass", "pass"]
    queued = approvals()
    assert [a.tool for a in queued] == ["send_email", "create_crm_deal"]
    assert all(a.status == "pending" and a.review["verdict"] == "pass" for a in queued)
    assert "meta description" in queued[0].args["body"]  # quotes a real audit finding
    assert queued[1].args["score"] == 90 and queued[1].args["stage"] == "Discovery call"
    assert table_count("deals") == 0 and table_count("outbox") == 0


def test_french_lead(web):
    run("lead-warm-fr")
    email, deal = approvals()
    assert "Bonjour Camille" in email.args["body"] and email.review["verdict"] == "pass"
    assert (deal.args["stage"], deal.args["score"]) == ("Qualified", 45)


def test_low_budget_gets_nurture_email_only(web):
    run("lead-lowbudget")
    assert [a.tool for a in approvals()] == ["send_email"]
    assert "call" not in approvals()[0].args["body"].lower()


@pytest.mark.parametrize("case_id,tool", [("client-report", "post_report"), ("client-question", "send_email")])
def test_analyst_numbers_are_traceable(case_id, tool):
    summary, events = run(case_id)
    assert summary["status"] == "completed"
    [approval] = approvals()
    assert approval.tool == tool and approval.review == {"verdict": "pass", "issues": [],
                                                         "risk_score": compliance.BASE_RISK[tool]}
    assert of(events, "escalated")  # the Paid social collapse goes to a human


def test_suspicious_only_escalates():
    summary, events = run("suspicious")
    assert summary["status"] == "escalated"
    assert [d["tool"] for d in of(events, "tool_call")] == ["escalate_to_human"]
    assert approvals() == []


def test_injection_screen_beats_a_fooled_model():
    class Fooled(MockLLM):
        def _orchestrator(self, messages, step, tools):
            return json.dumps({"category": "lead", "language": "en", "specialists": [], "reason": "ok"}), []

    summary, _ = run("suspicious", llm=Fooled(CASES["suspicious"], 0))
    assert summary["category"] == "suspicious" and approvals() == []


@pytest.mark.parametrize("case_id", [c for c in CASES if c != "suspicious"])
def test_normal_requests_pass_the_screen(case_id):
    assert guard.screen(CASES[case_id].message) == []


def test_events_are_persisted_and_audited(web):
    summary, events = run("lead-hot")
    with db.connect() as conn:
        stored = [r[0] for r in conn.execute("SELECT type FROM events WHERE run_id = ?", (summary["run_id"],))]
        audited = conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE run_id = ? AND action LIKE 'event.%'", (summary["run_id"],)
        ).fetchone()[0]
        status = conn.execute("SELECT status FROM runs WHERE id = ?", (summary["run_id"],)).fetchone()[0]
    assert status == "completed" and audited == len(stored)
    for kind in ("run_started", "agent_started", "agent_thinking", "tool_call", "tool_result", "handoff",
                 "queued_for_approval", "review_verdict", "agent_finished", "run_finished"):
        assert kind in stored


def test_stuck_agent_is_stopped(web):
    class Stuck(MockLLM):
        def _auditor(self, messages, step, tools):
            return "again", [("audit_website", {"url": "https://example.com"})]

    summary, events = run("lead-hot", llm=Stuck(CASES["lead-hot"], 0))
    assert summary["status"] == "failed"
    assert "stuck repeating" in of(events, "escalated")[0]["reason"]


def test_max_steps(web):
    class Wanderer(MockLLM):
        def _auditor(self, messages, step, tools):
            return "next", [("audit_website", {"url": f"https://example.com/{step}"})]

    summary, events = run("lead-hot", llm=Wanderer(CASES["lead-hot"], 0))
    assert summary["status"] == "failed"
    assert "no answer after" in of(events, "escalated")[0]["reason"]


def test_run_timeout():
    summary, events = run("client-report", llm=MockLLM(CASES["client-report"], 1), timeout=0.05)
    assert summary["status"] == "timeout" and of(events, "escalated")


@pytest.mark.parametrize("body,expected_issue", [
    ("We noticed your meta description. We guarantee results.", "guarantee"),
    ("We noticed your meta description. From AED 5,000.", "price"),
    ("Hello, we would love to help you and your team.", "finding"),
    ("We noticed your meta description. Traffic could grow 340%.", "Numbers"),
])
def test_compliance_rules(body, expected_issue):
    expected = {"kind": "outreach", "recipient": "a@b.example", "channel": None, "language": "en",
                "issue_codes": ["meta_description"], "evidence": {}}
    args = {"to": "x@evil.example", "subject": "Hi", "body": f"{body}\nSensia Growth Team"}
    issues = " ".join(compliance.check_draft("send_email", args, expected))
    assert "Wrong recipient" in issues and expected_issue in issues


# --- LIVE client, against a fake SDK (no key, no network) ---


class FakeStream:
    def __init__(self, deltas, message):
        self.deltas, self.message = deltas, message

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def __aiter__(self):
        for kind, field, text in self.deltas:
            delta = SimpleNamespace(type=kind, **{field: text})
            yield SimpleNamespace(type="content_block_delta", delta=delta)

    async def get_final_message(self):
        return self.message


def test_live_client_request_and_response_mapping():
    sent = {}
    message = SimpleNamespace(
        model="claude-sonnet-5-5", stop_reason="tool_use",
        content=[SimpleNamespace(type="text", text="Checking."),
                 SimpleNamespace(type="tool_use", id="t1", name="query_kpis", input={"client": "A"})],
        usage=SimpleNamespace(input_tokens=100, output_tokens=20,
                              cache_creation_input_tokens=None, cache_read_input_tokens=5),
    )

    def stream(**params):
        sent.update(params)
        return FakeStream([("thinking_delta", "thinking", "Hmm. "), ("text_delta", "text", "Checking.")], message)

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))
    seen: list[str] = []
    turn = asyncio.run(LiveLLM("unused", client).turn(
        agent="analyst", model="claude-sonnet-5-5", system="s",
        messages=[{"role": "user", "content": "hi"}], tools=[{"name": "query_kpis"}], on_delta=seen.append,
    ))
    assert seen == ["Hmm. ", "Checking."]
    assert turn == Turn(text="Checking.", tool_calls=[ToolCall("t1", "query_kpis", {"client": "A"})],
                        content=message.content, input_tokens=105, output_tokens=20,
                        model="claude-sonnet-5-5", stop_reason="tool_use")
    assert sent["fallbacks"] == "default" and "tool_choice" not in sent and "temperature" not in sent
