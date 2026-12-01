"""Command line runner: python -m app.run lead-hot --url https://example.com"""

import argparse
import asyncio
import dataclasses
import json
import sys

from app.agents.cases import CASES
from app.agents.engine import run_case


class TracePrinter:
    """Prints events as they arrive, with model text streaming inline."""

    def __init__(self) -> None:
        self.streaming: str | None = None  # agent whose text line is open

    def __call__(self, event: dict) -> None:
        kind, agent, data = event["type"], event["agent"], event["data"]
        if kind == "agent_thinking":
            if self.streaming != agent:
                self._end_line()
                print(f"  {agent:<12} | ", end="")
                self.streaming = agent
            print(data["delta"].replace("\n", f"\n  {'':<12} | "), end="", flush=True)
            return
        self._end_line()
        print(f"[{kind}] {agent}: {self._describe(kind, data)}", flush=True)

    def _end_line(self) -> None:
        if self.streaming:
            print()
            self.streaming = None

    @staticmethod
    def _describe(kind: str, data: dict) -> str:
        if kind == "handoff":
            return f"{data['from_agent']} -> {data['to_agent']} ({data['note']})"
        if kind == "tool_call":
            return f"{data['tool']}({_short(data['args'])})"
        if kind == "tool_result":
            return f"{data['tool']} -> {_short(data['result'])}"
        if kind == "review_verdict":
            return f"{data['tool']}: {data['verdict'].upper()} risk={data['risk_score']} {data['issues'] or ''}"
        if kind == "queued_for_approval":
            args = "\n".join(f"      {k}: {v}" for k, v in data["args"].items())
            return f"{data['tool']} id={data['approval_id'][:8]} [{data['review']['verdict']}]\n{args}"
        if kind == "agent_finished":
            plan = data.get("plan")
            if plan:
                return f"{plan['category']} ({plan['language']}) -> {plan['specialists']}: {plan['reason']}"
            return "done"
        return _short(data, 200)


def _short(value: object, limit: int = 140) -> str:
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "..."


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a demo case and print the full trace.")
    parser.add_argument("case", choices=[*CASES, "all"])
    parser.add_argument("--url", help="website to audit instead of the case's default")
    parser.add_argument("--competitor", action="append", default=[], help="up to two competitor URLs")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to a legacy code page

    for case_id in CASES if args.case == "all" else [args.case]:
        case = CASES[case_id]
        if args.url and case.url:
            case = dataclasses.replace(case, url=args.url)
        if args.competitor:
            case = dataclasses.replace(case, competitors=args.competitor[:2])
        print(f"\n=== {case.id}: {case.title} (invented demo data) ===")
        summary = asyncio.run(run_case(case, listener=TracePrinter()))
        print(f"=== {summary['status'].upper()} | tokens in={summary['input_tokens']} "
              f"out={summary['output_tokens']} | est. cost ${summary['cost_usd']:.4f} ===")


if __name__ == "__main__":
    main()
