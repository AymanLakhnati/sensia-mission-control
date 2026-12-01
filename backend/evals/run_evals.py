"""Print the eval scoreboard and write evals/report.json.

Run from backend/:  python evals/run_evals.py
Uses the real website audit (network). MOCK mode unless ANTHROPIC_API_KEY is set.
"""

import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402

from app import evals  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    board = asyncio.run(evals.run_suite(save=False))
    (HERE / "report.json").write_text(json.dumps(board, indent=2) + "\n", encoding="utf-8")

    table = Table(title=f"Eval suite ({board['mode'].upper()} mode)")
    for column in ("case", "outcome", "checks", "steps", "latency", "tokens", "cost", "result"):
        table.add_column(column, justify="left" if column in ("case", "outcome") else "right")
    for r in board["results"]:
        passed = sum(c["passed"] for c in r["checks"])
        table.add_row(
            r["case_id"], r["outcome"], f"{passed}/{len(r['checks'])}", str(r["steps"]),
            f"{r['latency_seconds']:.2f}s", str(r["tokens"]), f"${r['cost_usd']:.4f}",
            "[green]PASS[/]" if r["passed"] else "[red]FAIL[/]",
        )

    console = Console(width=100)
    console.print(table)
    console.print(
        f"Pass rate {board['pass_rate']:.0%} ({board['cases_passed']}/{board['cases_total']} cases, "
        f"{board['checks_passed']}/{board['checks_total']} checks) | avg steps {board['avg_steps']} | "
        f"avg latency {board['avg_latency_seconds']}s | tokens {board['tokens']} | cost ${board['cost_usd']:.4f}"
    )
    for r in board["results"]:
        for check in r["checks"]:
            if not check["passed"]:
                console.print(f"[red]FAILED[/] {r['case_id']}: {check['name']}")
    return 0 if board["cases_passed"] == board["cases_total"] else 1


if __name__ == "__main__":
    sys.exit(main())
