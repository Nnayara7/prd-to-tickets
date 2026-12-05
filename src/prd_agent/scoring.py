"""How a backlog is graded: deterministic checks first, an LLM judge second.

Deterministic checks are cheap, exact and never flaky, so they cover everything
that can be checked by looking at PRD refs. The judge covers what can't: whether
acceptance criteria are actually testable, whether scope was invented, etc.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import anthropic
from pydantic import BaseModel, Field

from .agent import Usage
from .backlog import PRIORITY_DEFINITION, Backlog
from .prd import PRD
from .render import to_markdown


@dataclass
class Checks:
    coverage: float
    """Share of must-cover requirements cited by at least one story."""
    ambiguity_recall: float
    """Share of planted ambiguities cited by at least one open question."""
    scope_leaks: list[str]
    """Stories citing an out-of-scope block."""
    missed: list[str] = field(default_factory=list)
    missed_ambiguities: list[str] = field(default_factory=list)


def _block_ref(prd: PRD, snippet: str) -> str:
    block = prd.find(snippet)
    if block is None:
        raise ValueError(f"Eval case snippet not found in PRD: {snippet!r}")
    return block.ref


def deterministic_checks(prd: PRD, backlog: Backlog, case: dict[str, Any]) -> Checks:
    story_refs = {r for s in backlog.stories for r in s.prd_refs}
    question_refs = {r for q in backlog.open_questions for r in q.prd_refs}

    missed = [s for s in case["must_cover"] if _block_ref(prd, s) not in story_refs]
    ambiguities = [a["snippet"] for a in case.get("planted_ambiguities", [])]
    missed_amb = [s for s in ambiguities if _block_ref(prd, s) not in question_refs]
    oos_refs = {_block_ref(prd, s) for s in case.get("out_of_scope", [])}
    leaks = [s.id for s in backlog.stories if oos_refs & set(s.prd_refs)]

    return Checks(
        coverage=1 - len(missed) / len(case["must_cover"]),
        ambiguity_recall=(1 - len(missed_amb) / len(ambiguities)) if ambiguities else 1.0,
        scope_leaks=leaks,
        missed=missed,
        missed_ambiguities=missed_amb,
    )


# ---------------------------------------------------------------------------
# LLM judge


class Criterion(BaseModel):
    score: int = Field(description="1 (poor) to 5 (excellent)")
    reason: str = Field(description="One or two sentences citing specific story ids.")


class Verdict(BaseModel):
    testable_acceptance_criteria: Criterion
    story_size_and_independence: Criterion
    faithful_to_prd: Criterion
    prioritisation: Criterion
    invented_scope: list[str] = Field(description="Stories or criteria that add scope the PRD does not ask for.")

    @property
    def mean(self) -> float:
        scores = [
            self.testable_acceptance_criteria.score,
            self.story_size_and_independence.score,
            self.faithful_to_prd.score,
            self.prioritisation.score,
        ]
        return sum(scores) / len(scores)


JUDGE_PROMPT = (
    """\
You are reviewing a backlog that was generated from a PRD, the way a demanding \
engineering manager would before sprint planning. Score each criterion from 1 to 5 \
and be specific: cite story ids.

- testable_acceptance_criteria: could QA write a test from each criterion without asking anyone?
- story_size_and_independence: are stories small, independently shippable, and not duplicated?
- faithful_to_prd: does the backlog do what the PRD asks, no more and no less?
- prioritisation: do priorities follow this definition?

"""
    + PRIORITY_DEFINITION
    + """

A 5 means you would take this backlog into planning unchanged. Reserve it.

<prd>
{prd}
</prd>

<backlog>
{backlog}
</backlog>
"""
)


@dataclass
class JudgeResult:
    verdict: Verdict
    model: str
    usage: Usage

    @property
    def cost_usd(self) -> float | None:
        return self.usage.cost_usd(self.model)


def judge(
    prd: PRD, backlog: Backlog | str, *, client: anthropic.Anthropic | None = None, model: str = "claude-opus-5-5"
) -> JudgeResult:
    """Grade a backlog. ``backlog`` may be a Backlog or its stored Markdown rendering."""
    backlog_md = backlog if isinstance(backlog, str) else to_markdown(backlog)
    client = client or anthropic.Anthropic()
    response = client.messages.parse(
        model=model,
        max_tokens=16000,
        output_config={"effort": "high"},
        messages=[{"role": "user", "content": JUDGE_PROMPT.format(prd=prd.render(), backlog=backlog_md)}],
        output_format=Verdict,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"Judge returned no verdict (stop_reason={response.stop_reason}).")
    usage = Usage()
    usage.add(response.usage)
    return JudgeResult(verdict=response.parsed_output, model=model, usage=usage)
