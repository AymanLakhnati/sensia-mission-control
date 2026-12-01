"""Google PageSpeed Insights v5 (no key), with a 24 hour SQLite cache."""

import json
import time
from typing import Any

import httpx

from app import db

API_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
CATEGORIES = ("performance", "seo", "accessibility", "best-practices")
TIMEOUT_SECONDS = 45
CACHE_SECONDS = 24 * 60 * 60


def parse_psi(data: dict[str, Any]) -> dict[str, Any]:
    """Reduce the large API response to scores and Core Web Vitals."""
    lighthouse = data["lighthouseResult"]
    categories = lighthouse["categories"]
    audits = lighthouse.get("audits", {})

    def number(audit_id: str) -> float | None:
        return audits.get(audit_id, {}).get("numericValue")

    def rounded(value: float | None, digits: int | None = None) -> float | None:
        return None if value is None else round(value, digits)

    scores = {}
    for name in CATEGORIES:
        score = categories.get(name, {}).get("score")
        scores[name] = None if score is None else round(score * 100)

    return {
        "available": True,
        "scores": scores,
        "vitals": {
            "lcp_ms": rounded(number("largest-contentful-paint")),
            "cls": rounded(number("cumulative-layout-shift"), 3),
            "tbt_ms": rounded(number("total-blocking-time")),
        },
        "page_weight_kb": rounded((number("total-byte-weight") or 0) / 1024) or None,
    }


def run_pagespeed(url: str) -> dict[str, Any]:
    """Never raises: if PageSpeed fails, the audit continues with HTML data only."""
    key = f"psi:mobile:{url}"
    db.init_db()
    with db.connect() as conn:
        row = conn.execute(
            "SELECT value FROM cache WHERE key = ? AND stored_at > ?",
            (key, time.time() - CACHE_SECONDS),
        ).fetchone()
    if row:
        return {**json.loads(row["value"]), "cached": True}

    params = [("url", url), ("strategy", "mobile")] + [("category", c) for c in CATEGORIES]
    try:
        response = httpx.get(API_URL, params=params, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        result = parse_psi(response.json())
    except httpx.HTTPStatusError as exc:
        return {"available": False, "error": f"PageSpeed answered HTTP {exc.response.status_code}"}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        return {"available": False, "error": f"PageSpeed failed: {type(exc).__name__}"}

    with db.connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO cache (key, value, stored_at) VALUES (?,?,?)",
            (key, json.dumps(result), time.time()),
        )
    return {**result, "cached": False}
