from datetime import date, timedelta

from app import kpis
from app.tools import run_tool


def days(values):
    return [(date(2026, 1, 1) + timedelta(days=i), v) for i, v in enumerate(values)]


def test_z_score_math():
    # Baseline mean 100, sample stdev 2: a value of 40 is z = -30 and -60%.
    [found] = kpis.find_anomalies(days([98, 102, 98, 102, 98, 102, 98, 102, 100, 40]))
    baseline = [98, 102, 98, 102, 98, 102, 98, 102, 100]
    assert found["value"] == 40
    assert found["baseline"] == 100
    assert found["change_pct"] == -60.0
    assert found["z"] == round((40 - 100) / kpis.stdev(baseline), 1)


def test_sustained_drop_stays_flagged():
    found = kpis.find_anomalies(days([98, 102] * 5 + [35, 35, 35, 35]))
    assert len(found) == 4


def test_cpa_and_roas():
    row = {"sessions": 10, "spend_aed": 500, "conversions": 20, "revenue_aed": 2000}
    assert kpis.totals([row])["cpa_aed"] == 25
    assert kpis.totals([row])["roas"] == 4
    free = {**row, "spend_aed": 0}
    assert kpis.totals([free])["cpa_aed"] is None
    assert kpis.totals([free])["roas"] is None


def test_seeded_anomalies_are_found():
    result = run_tool("query_kpis", {"client": "atlas home", "start": "2026-11-03", "end": "2026-11-30"})
    flagged = {(a["channel"], a["metric"], a["date"]): a["change_pct"] for a in result["anomalies"]}

    drops = [flagged[("Paid social", "conversions", f"2026-11-{d}")] for d in (27, 28, 29, 30)]
    assert all(-70 < pct < -60 for pct in drops)
    assert not any(a["channel"] == "Paid social" and a["metric"] == "spend_aed" for a in result["anomalies"])
    assert 35 < flagged[("Organic", "sessions", "2026-11-27")] < 45
    # Nothing else is flagged: normal noise produces no false alarms.
    assert {a["channel"] for a in result["anomalies"]} == {"Paid social", "Organic"}
    paid = result["channels"]["Paid social"]["week_over_week"]["change_pct"]
    assert paid["conversions"] < -30 and paid["cpa_aed"] > 40


def test_unknown_client():
    result = run_tool("query_kpis", {"client": "Nobody", "start": "2026-11-03", "end": "2026-11-30"})
    assert result["ok"] is False
