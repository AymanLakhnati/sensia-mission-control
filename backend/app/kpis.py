"""KPI maths. Every number is computed here in Python, never by a language model."""

from datetime import date, timedelta
from statistics import mean, stdev
from typing import Any

from app import db

METRICS = ("sessions", "spend_aed", "conversions", "revenue_aed")
BASELINE_DAYS = 14
MIN_BASELINE_DAYS = 7
Z_THRESHOLD = 3.0
MIN_CHANGE_PCT = 20.0  # ignore statistically odd but commercially tiny moves


def pct_change(new: float, old: float) -> float | None:
    return None if old == 0 else round((new - old) / old * 100, 1)


def totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Sum the metrics and derive CPA and ROAS (None when not meaningful)."""
    result: dict[str, Any] = {m: round(sum(r[m] for r in rows), 2) for m in METRICS}
    spend, conversions = result["spend_aed"], result["conversions"]
    result["cpa_aed"] = round(spend / conversions, 2) if spend and conversions else None
    result["roas"] = round(result["revenue_aed"] / spend, 2) if spend else None
    return result


def find_anomalies(series: list[tuple[date, float]]) -> list[dict[str, Any]]:
    """Z-score each day against the previous normal days.

    Flagged days are kept out of the baseline, so a drop that lasts several days
    stays flagged instead of becoming the new normal.
    """
    normal: list[float] = []
    found: list[dict[str, Any]] = []
    for day, value in series:
        window = normal[-BASELINE_DAYS:]
        if len(window) >= MIN_BASELINE_DAYS:
            average, spread = mean(window), stdev(window)
            change = pct_change(value, average)
            if spread > 0 and change is not None:
                z = (value - average) / spread
                if abs(z) >= Z_THRESHOLD and abs(change) >= MIN_CHANGE_PCT:
                    found.append(
                        {"date": day.isoformat(), "value": value, "baseline": round(average, 1),
                         "change_pct": change, "z": round(z, 1)}
                    )
                    continue
        normal.append(value)
    return found


def _compare(current: list[dict], previous: list[dict]) -> dict[str, Any]:
    now, before = totals(current), totals(previous)
    change = {
        name: pct_change(now[name], before[name])
        if now[name] is not None and before[name] is not None else None
        for name in now
    }
    return {"current": now, "previous": before, "change_pct": change}


def query_kpis(client: str, start: date, end: date) -> dict[str, Any]:
    with db.connect() as conn:
        # History before `start` is loaded too: baselines and week-over-week need it.
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM kpi_daily WHERE client = ? AND day <= ? ORDER BY day, channel",
                (client, end.isoformat()),
            )
        ]
    in_range = [r for r in rows if r["day"] >= start.isoformat()]
    if not in_range:
        return {"ok": False, "error": f"no KPI data for '{client}' between {start} and {end}"}

    def between(data: list[dict], first: date, last: date) -> list[dict]:
        return [r for r in data if first.isoformat() <= r["day"] <= last.isoformat()]

    last_day = date.fromisoformat(in_range[-1]["day"])
    this_week = (last_day - timedelta(days=6), last_day)
    prior_week = (last_day - timedelta(days=13), last_day - timedelta(days=7))

    channels, anomalies = {}, []
    for channel in sorted({r["channel"] for r in rows}):
        mine = [r for r in rows if r["channel"] == channel]
        channels[channel] = {
            **totals([r for r in mine if r["day"] >= start.isoformat()]),
            "week_over_week": _compare(between(mine, *this_week), between(mine, *prior_week)),
        }
        for metric in METRICS:
            series = [(date.fromisoformat(r["day"]), r[metric]) for r in mine]
            anomalies += [
                {"channel": channel, "metric": metric, **a}
                for a in find_anomalies(series)
                if a["date"] >= start.isoformat()
            ]

    daily = [
        {"date": day, **totals([r for r in in_range if r["day"] == day])}
        for day in sorted({r["day"] for r in in_range})
    ]
    return {
        "ok": True,
        "client": client,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "totals": totals(in_range),
        "week_over_week": _compare(between(rows, *this_week), between(rows, *prior_week)),
        "channels": channels,
        "daily": daily,
        "anomalies": sorted(anomalies, key=lambda a: -abs(a["z"])),
    }


def channel_series(client: str) -> list[dict[str, Any]]:
    """One row per day and channel, for charts."""
    with db.connect() as conn:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT day AS date, channel, sessions, spend_aed, conversions, revenue_aed"
                " FROM kpi_daily WHERE client = ? ORDER BY day, channel",
                (client,),
            )
        ]
