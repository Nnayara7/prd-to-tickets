"""Re-grade stored backlogs with the current judge, without re-running the agent.

    python evals/rejudge.py evals/results/<baseline> evals/results/<candidate>

Use it after changing the judge's rubric: every version being compared must be
graded by the same judge, or the comparison means nothing. Only the judge is
billed. Writes rejudged-<timestamp>.json next to each results.json.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

from prd_agent.agent import DEFAULT_MODEL
from prd_agent.prd import load_prd
from prd_agent.scoring import judge

HERE = Path(__file__).parent
CRITERIA = ["testable_acceptance_criteria", "story_size_and_independence", "faithful_to_prd", "prioritisation"]


def rejudge(results_dir: Path, model: str) -> dict:
    cases = {c["id"]: c for c in json.loads((HERE / "cases.json").read_text())}
    rows = json.loads((results_dir / "results.json").read_text())["rows"]
    out, cost = [], 0.0
    for r in rows:
        print(f"→ {results_dir.name} {r['case']} run {r['run']}", file=sys.stderr)
        prd = load_prd(HERE / cases[r["case"]]["prd"])
        backlog_md = (results_dir / f"{r['case']}-{r['run']}.md").read_text()
        judged = judge(prd, backlog_md, model=model)
        cost += judged.cost_usd or 0
        out.append(
            {"case": r["case"], "run": r["run"], "judge": judged.verdict.mean, "verdict": judged.verdict.model_dump()}
        )
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (results_dir / f"rejudged-{stamp}.json").write_text(json.dumps({"judge_model": model, "rows": out}, indent=2))
    summary = {"dir": results_dir.name, "cost_usd": cost, "judge": statistics.mean(o["judge"] for o in out),
               "judge_sd": statistics.stdev(o["judge"] for o in out) if len(out) > 1 else 0.0}  # fmt: skip
    for c in CRITERIA:
        summary[c] = statistics.mean(o["verdict"][c]["score"] for o in out)
    return summary


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("dirs", nargs="+", type=Path)
    p.add_argument("--judge-model", default=DEFAULT_MODEL)
    args = p.parse_args()
    summaries = [rejudge(d, args.judge_model) for d in args.dirs]

    cols = ["dir", "judge", "judge_sd", *CRITERIA, "cost_usd"]
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for s in summaries:
        print("| " + " | ".join(f"{s[c]:.2f}" if isinstance(s[c], float) else str(s[c]) for c in cols) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
