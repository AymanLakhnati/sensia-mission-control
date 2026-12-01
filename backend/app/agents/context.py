"""Everything one run carries: the brain, the event stream and the token meter."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app import db
from app.agents.llm import LLM, Turn
from app.config import Settings, estimate_cost

Listener = Callable[[dict[str, Any]], None]


@dataclass
class RunContext:
    run_id: str
    llm: LLM
    settings: Settings
    listener: Listener | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def emit(self, type_: str, agent: str, **data: Any) -> None:
        """Store an event and pass it to whoever is watching."""
        db.add_event(self.run_id, type_, agent, data)
        self._notify(type_, agent, data)

    def delta(self, agent: str, text: str) -> None:
        """Live text fragment. Not stored one by one: the full text is stored per turn."""
        self._notify("agent_thinking", agent, {"delta": text})

    def store_thinking(self, agent: str, text: str) -> None:
        if text:
            db.add_event(self.run_id, "agent_thinking", agent, {"text": text})

    def count(self, turn: Turn) -> None:
        self.input_tokens += turn.input_tokens
        self.output_tokens += turn.output_tokens
        if not self.settings.mock_mode:
            self.cost_usd += estimate_cost(turn.model, turn.input_tokens, turn.output_tokens)

    def _notify(self, type_: str, agent: str, data: dict[str, Any]) -> None:
        if self.listener:
            self.listener({"type": type_, "run_id": self.run_id, "agent": agent, "data": data})
