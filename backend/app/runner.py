"""Runs in the background and the live event stream that watchers follow."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from app import db
from app.agents.cases import Case
from app.agents.engine import run_case
from app.config import get_settings


class RunStream:
    """All events of one running run, kept in order in memory.

    Every watcher reads the same list from the start, so replay and live events cannot
    overlap or leave a gap.
    """

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.done = False
        self._changed = asyncio.Event()

    def publish(self, event: dict[str, Any]) -> None:
        self.events.append(event)
        self._wake()

    def close(self) -> None:
        self.done = True
        self._wake()

    def _wake(self) -> None:
        self._changed.set()
        self._changed = asyncio.Event()

    async def follow(self) -> AsyncIterator[dict[str, Any]]:
        position = 0
        while True:
            changed = self._changed  # taken before reading, so no wake-up is missed
            while position < len(self.events):
                yield self.events[position]
                position += 1
            if self.done:
                return
            await changed.wait()


_streams: dict[str, RunStream] = {}  # only runs that are still going
_tasks: set[asyncio.Task] = set()  # asyncio needs a reference or a task can vanish


def start(case: Case) -> str:
    """Create the run row, start the agents in the background and return the id."""
    mode = "mock" if get_settings().mock_mode else "live"
    run_id = db.create_run(f"{case.id}: {case.title}", mode)
    stream = _streams[run_id] = RunStream()

    async def work() -> None:
        try:
            await run_case(case, listener=stream.publish, run_id=run_id)
        except Exception as exc:  # run_case handles agent errors; this is a last resort
            db.add_event(run_id, "run_finished", "orchestrator", {"status": "failed", "error": str(exc)})
            db.finish_run(run_id, "failed", None, 0, 0, 0.0)
            stream.publish({"type": "run_finished", "run_id": run_id, "agent": "orchestrator",
                            "data": {"status": "failed", "error": str(exc)}})
        finally:
            stream.close()
            _streams.pop(run_id, None)

    task = asyncio.create_task(work())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return run_id


async def events(run_id: str) -> AsyncIterator[dict[str, Any]]:
    """Live events while the run is going; stored events once it has finished."""
    stream = _streams.get(run_id)
    if stream:
        async for event in stream.follow():
            yield event
    else:
        for event in db.get_events(run_id):
            yield event


async def shutdown() -> None:
    for task in _tasks:
        task.cancel()
    await asyncio.gather(*_tasks, return_exceptions=True)
