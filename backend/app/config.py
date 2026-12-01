"""Settings read from the environment (and an optional .env at the repo root)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR.parent / ".env")


# USD per million tokens: (input, output). Estimates only; check the current price list.
# Haiku 5.5 costs more for prompts over 100K tokens, which this app never sends.
PRICES_USD_PER_MTOK = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Unknown models are priced at the dearest rate, so cost is not understated."""
    price_in, price_out = PRICES_USD_PER_MTOK.get(model, max(PRICES_USD_PER_MTOK.values()))
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str | None
    model: str
    fast_model: str
    db_path: Path

    @property
    def mock_mode(self) -> bool:
        """No API key means MOCK mode. There is no separate flag to get wrong."""
        return not self.anthropic_api_key


def get_settings() -> Settings:
    """Read the environment on every call, so tests can change it."""
    return Settings(
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip() or None,
        model=os.getenv("MODEL") or "claude-sonnet-5-5",
        fast_model=os.getenv("FAST_MODEL") or "claude-haiku-5-5",
        db_path=Path(os.getenv("DB_PATH") or BACKEND_DIR / "mission_control.db"),
    )
