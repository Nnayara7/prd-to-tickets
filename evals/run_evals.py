"""Run the agent on every eval case and score the results.

    python evals/run_evals.py                  # all cases, once each, with the judge
    python evals/run_evals.py --repeats 3      # measure run-to-run variance
    python evals/run_evals.py --no-judge       # deterministic checks only (cheaper)
    python evals/run_evals.py --case webhook-retries --effort medium

Each run costs real API tokens; the summary prints the cost of the agent and the judge.
Results are written to evals/results/<timestamp>/.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from dataclasses import asdict
from pathlib import Path

from prd_agent.agent import DEFAULT_MODEL, run_agent
from prd_agent.prd import load_prd
from prd_agent.render import to_json, to_markdown
from prd_agent.scoring import deterministic_checks, judge

HERE = Path(__file__).parent


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--case", action="append", help="run only these case ids")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--effort", default="high")
    p.add_argument("--judge-model", default=DEFAULT_MODEL)
    p.add_argument("--no-judge", action="store_true")
    args = p.parse_args()

    cases = json.loads((HERE / "cases.json").read_text())
    if args.case:
        cases = [c for c in cases if c["id"] in args.case]
    out_dir = HERE / "results" / time.strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True)

    rows = []
    for case in cases:
        prd = load_prd(HERE / case["prd"])
        for i in range(args.repeats):
            print(f"→ {case['id']} run {i + 1}/{args.repeats}", file=sys.stderr)
            result = run_agent(prd, model=args.model, effort=args.effort)
            checks = deterministic_checks(prd, result.backlog, case)
            judged = None if args.no_judge else judge(prd, result.backlog, model=args.judge_model)
            verdict = judged.verdict if judged else None

            (out_dir / f"{case['id']}-{i + 1}.md").write_text(to_markdown(result.backlog))
            (out_dir / f"{case['id']}-{i + 1}.json").write_text(to_json(result.backlog))
            rows.append(
                {
                    "case": case["id"],
                    "run": i + 1,
                    "coverage": checks.coverage,
                    "ambiguity_recall": checks.ambiguity_recall,
                    "scope_leaks": len(checks.scope_leaks),
                    "judge": verdict.mean if verdict else None,
                    "stories": len(result.backlog.stories),
                    "questions": len(result.backlog.open_questions),
                    "rejected_calls": result.tool_errors,
                    "turns": result.turns,
                    "seconds": round(result.seconds, 1),
                    "agent_cost_usd": result.cost_usd,
                    "judge_cost_usd": judged.cost_usd if judged else None,
                    "details": {
                        "checks": asdict(checks),
                        "verdict": verdict.model_dump() if verdict else None,
                        "summary": result.summary,
                    },
                }
            )

    (out_dir / "results.json").write_text(json.dumps({"args": vars(args), "rows": rows}, indent=2))
    _print_table(rows)
    print(f"\nFull results: {out_dir}", file=sys.stderr)
    return 0


def _print_table(rows: list[dict]) -> None:
    cols = ["case", "run", "coverage", "ambiguity_recall", "scope_leaks", "judge", "stories", "questions",
            "rejected_calls", "seconds", "agent_cost_usd", "judge_cost_usd"]  # fmt: skip

    def fmt(v):
        if isinstance(v, float):
            return f"{v:.2f}"
        return "-" if v is None else str(v)

    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for r in rows:
        print("| " + " | ".join(fmt(r[c]) for c in cols) + " |")

    def mean(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return statistics.mean(vals) if vals else None

    agent_total = sum(r["agent_cost_usd"] or 0 for r in rows)
    judge_total = sum(r["judge_cost_usd"] or 0 for r in rows)
    print(
        f"\nMean coverage {fmt(mean('coverage'))} · ambiguity recall {fmt(mean('ambiguity_recall'))} · "
        f"judge {fmt(mean('judge'))}/5 · cost ${agent_total + judge_total:.2f} "
        f"(agent ${agent_total:.2f} + judge ${judge_total:.2f})"
    )


if __name__ == "__main__":
    raise SystemExit(main())
