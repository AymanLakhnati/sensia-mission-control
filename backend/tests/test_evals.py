"""The eval suite as CI tests: one per demo case, in MOCK mode, with no network."""

import asyncio

import pytest

from app import evals
from app.agents.cases import CASES


def test_every_demo_case_has_rules():
    assert list(evals.RULES) == list(CASES)


@pytest.mark.parametrize("case_id", list(evals.RULES))
def test_case(case_id, web):
    """must_call, must_queue and never_call, plus outcome, language and score."""
    result = asyncio.run(evals.evaluate(case_id))
    assert [c["name"] for c in result["checks"] if not c["passed"]] == []


def test_a_broken_rule_is_reported(web, monkeypatch):
    """Guards against a suite that can only ever pass."""
    rules = {**evals.RULES["report"], "never_call": ["query_kpis"]}
    monkeypatch.setitem(evals.RULES, "report", rules)
    result = asyncio.run(evals.evaluate("report"))
    assert result["passed"] is False
    assert [c["name"] for c in result["checks"] if not c["passed"]] == ["never calls query_kpis"]
