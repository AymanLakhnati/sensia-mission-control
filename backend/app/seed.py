"""Demo data. Every company, person and number here is INVENTED.

Run `python -m app.seed` from backend/ to create the database.
"""

import json
import random
from datetime import date, timedelta
from typing import Any

from app import db

DISCLAIMER = "All companies, people and numbers in this demo are invented."

CLIENT = {
    "name": "Atlas Home",
    "domain": "atlashome.example",
    "market": "UAE",
    "contact_name": "Lina Haddad",
    "contact_email": "lina.haddad@atlashome.example",
    "services": ["E-commerce", "SEO", "Paid social", "Email"],
}

PLAYBOOK: dict[str, Any] = {
    "qualification": {
        "budget_aed_monthly": [
            {"min": 10000, "points": 35},
            {"min": 3000, "points": 20},
            {"min": 0, "points": 0, "outcome": "Not a fit: send a nurture email only"},
        ],
        "signals": {
            "live_business": 15,
            "clear_need": 20,
            "decision_maker": 10,
            "uae_or_europe_growth": 10,
        },
        "stages": [
            {"min_score": 60, "label": "hot", "stage": "Discovery call"},
            {"min_score": 40, "label": "warm", "stage": "Qualified"},
            {"min_score": 0, "label": "nurture", "stage": None},
        ],
    },
    "services": [
        "Web design and development",
        "E-commerce",
        "SEO",
        "Paid social",
        "Email marketing",
        "AI and business analysis",
    ],
    "tone": [
        "Write in the lead's language.",
        "Mention one concrete finding about their website.",
        "Never state prices or guarantees.",
        "Sign as 'Sensia Growth Team'.",
    ],
}

# Fixed demo exchange rates, not live market rates.
AED_PER_UNIT = {"AED": 1.0, "EUR": 4.0, "USD": 3.6725}

KPI_START = date(2026, 11, 3)
KPI_END = date(2026, 11, 30)
BLACK_FRIDAY = date(2026, 11, 27)

# Typical day per channel: sessions, spend_aed, conversions, revenue_aed
BASELINES = {
    "Organic": (1800, 0, 42, 14700),
    "Paid social": (1500, 2200, 40, 11200),
    "Google Ads": (950, 1800, 34, 10900),
    "Email": (600, 120, 26, 8300),
    "TikTok": (1100, 900, 15, 3600),
}


def kpi_rows() -> list[tuple]:
    """Four weeks of daily KPIs. A fixed random seed gives the same numbers every time."""
    rng = random.Random(42)
    rows = []
    for offset in range((KPI_END - KPI_START).days + 1):
        day = KPI_START + timedelta(days=offset)
        for channel, base in BASELINES.items():
            sessions, spend, conversions, revenue = (v * rng.uniform(0.94, 1.06) for v in base)
            # Planted anomaly: paid social conversions collapse while spend continues.
            if channel == "Paid social" and day >= BLACK_FRIDAY:
                conversions, revenue = base[2] * 0.35, base[3] * 0.35
            # Planted win: organic jumps on Black Friday.
            if channel == "Organic" and day == BLACK_FRIDAY:
                sessions, conversions, revenue = (base[i] * 1.4 for i in (0, 2, 3))
            rows.append(
                (CLIENT["name"], day.isoformat(), channel, round(sessions),
                 round(spend, 2), round(conversions), round(revenue, 2))
            )
    return rows


def seed() -> None:
    """Create tables and insert demo data. Safe to run repeatedly."""
    db.init_db()
    with db.transaction() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO clients VALUES (?,?,?,?,?,?)",
            (CLIENT["name"], CLIENT["domain"], CLIENT["market"], CLIENT["contact_name"],
             CLIENT["contact_email"], json.dumps(CLIENT["services"])),
        )
        conn.executemany("INSERT OR IGNORE INTO kpi_daily VALUES (?,?,?,?,?,?,?)", kpi_rows())


if __name__ == "__main__":
    seed()
    print(f"Seeded. {DISCLAIMER}")
