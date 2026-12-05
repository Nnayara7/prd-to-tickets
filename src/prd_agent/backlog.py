"""The backlog the agent builds, plus the rules every ticket must satisfy.

Validation lives here, not in the prompt: when the model breaks a rule, the tool
returns an error message and the model fixes its own call. Rules in code are
testable and can't be "forgotten" by the model halfway through a long PRD.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .prd import PRD

Priority = Literal["P0", "P1", "P2", "P3"]
ALLOWED_POINTS = (1, 2, 3, 5)
MIN_ACCEPTANCE_CRITERIA = 2

# One definition of priority, shared by the agent's prompt and the judge's rubric.
# If the two disagree on what P0 means, optimising one against the other is a tug-of-war.
PRIORITY_DEFINITION = """\
- P0: the minimum path. Without it the PRD's goal can't be reached, or launch would be \
unsafe (data loss, security, legal).
- P1: required by the PRD for launch, but can be built after the P0 path works.
- P2: the PRD marks it as optional or nice to have.
- P3: the PRD marks it as later or a follow-up.
Every requirement the PRD lists is P0 or P1 unless the PRD itself says otherwise. A P0 \
story must not depend on a story with lower priority."""


class ToolError(Exception):
    """A rule violation reported back to the model as an ``is_error`` tool result."""


class Epic(BaseModel):
    id: str
    title: str
    goal: str
    prd_refs: list[str]


class Story(BaseModel):
    id: str
    epic_id: str
    title: str
    user_story: str
    acceptance_criteria: list[str]
    priority: Priority
    story_points: int
    prd_refs: list[str]


class OpenQuestion(BaseModel):
    id: str
    question: str
    why_it_matters: str
    prd_refs: list[str]
    blocking: bool


class Backlog(BaseModel):
    prd_title: str
    epics: list[Epic] = Field(default_factory=list)
    stories: list[Story] = Field(default_factory=list)
    open_questions: list[OpenQuestion] = Field(default_factory=list)


class BacklogBuilder:
    """Owns the backlog state and enforces the ticket rules."""

    def __init__(self, prd: PRD):
        self.prd = prd
        self.backlog = Backlog(prd_title=prd.title)

    # -- helpers -----------------------------------------------------------
    def _check_refs(self, refs: list[str]) -> list[str]:
        if not refs:
            raise ToolError("prd_refs must cite at least one PRD block, e.g. ['S2.1'].")
        unknown = sorted(set(refs) - self.prd.refs)
        if unknown:
            raise ToolError(
                f"Unknown PRD refs {unknown}. Only cite refs that appear in the PRD in square brackets, like [S2.1]."
            )
        return list(dict.fromkeys(refs))  # dedupe, keep order

    def _epic(self, epic_id: str) -> Epic:
        for e in self.backlog.epics:
            if e.id == epic_id:
                return e
        known = [e.id for e in self.backlog.epics] or "none yet"
        raise ToolError(f"Epic {epic_id!r} does not exist. Existing epics: {known}.")

    # -- tool operations ---------------------------------------------------
    def create_epic(self, title: str, goal: str, prd_refs: list[str]) -> Epic:
        if any(e.title.strip().lower() == title.strip().lower() for e in self.backlog.epics):
            raise ToolError(f"An epic titled {title!r} already exists; reuse it.")
        epic = Epic(
            id=f"E{len(self.backlog.epics) + 1}",
            title=title.strip(),
            goal=goal.strip(),
            prd_refs=self._check_refs(prd_refs),
        )
        self.backlog.epics.append(epic)
        return epic

    def create_story(
        self,
        epic_id: str,
        title: str,
        user_story: str,
        acceptance_criteria: list[str],
        priority: Priority,
        story_points: int,
        prd_refs: list[str],
    ) -> Story:
        self._epic(epic_id)
        criteria = [c.strip() for c in acceptance_criteria if c.strip()]
        if len(criteria) < MIN_ACCEPTANCE_CRITERIA:
            raise ToolError(
                f"A story needs at least {MIN_ACCEPTANCE_CRITERIA} testable acceptance "
                "criteria (cover the happy path and at least one edge or failure case)."
            )
        if story_points not in ALLOWED_POINTS:
            hint = " Split it into smaller stories." if story_points > max(ALLOWED_POINTS) else ""
            raise ToolError(f"story_points must be one of {ALLOWED_POINTS}.{hint}")
        if priority not in ("P0", "P1", "P2", "P3"):
            raise ToolError("priority must be one of P0, P1, P2, P3.")
        story = Story(
            id=f"{epic_id}-S{sum(s.epic_id == epic_id for s in self.backlog.stories) + 1}",
            epic_id=epic_id,
            title=title.strip(),
            user_story=user_story.strip(),
            acceptance_criteria=criteria,
            priority=priority,
            story_points=story_points,
            prd_refs=self._check_refs(prd_refs),
        )
        self.backlog.stories.append(story)
        return story

    def flag_open_question(
        self, question: str, why_it_matters: str, prd_refs: list[str], blocking: bool
    ) -> OpenQuestion:
        q = OpenQuestion(
            id=f"Q{len(self.backlog.open_questions) + 1}",
            question=question.strip(),
            why_it_matters=why_it_matters.strip(),
            prd_refs=self._check_refs(prd_refs),
            blocking=blocking,
        )
        self.backlog.open_questions.append(q)
        return q

    def coverage(self) -> tuple[set[str], set[str]]:
        """(cited refs, uncited refs) across epics, stories and questions."""
        cited: set[str] = set()
        for item in [*self.backlog.epics, *self.backlog.stories, *self.backlog.open_questions]:
            cited.update(item.prd_refs)
        return cited, self.prd.refs - cited

    def summary(self) -> str:
        """Compact view the agent uses to review its own work."""
        b = self.backlog
        lines = [f"{len(b.epics)} epics, {len(b.stories)} stories, {len(b.open_questions)} open questions."]
        for e in b.epics:
            lines.append(f"{e.id} {e.title}  refs={e.prd_refs}")
            for s in (s for s in b.stories if s.epic_id == e.id):
                lines.append(f"  {s.id} [{s.priority}, {s.story_points}pt] {s.title}  refs={s.prd_refs}")
        for q in b.open_questions:
            lines.append(f"{q.id} {'(blocking) ' if q.blocking else ''}{q.question}  refs={q.prd_refs}")
        _, uncited = self.coverage()
        if uncited:
            lines.append(f"PRD blocks not cited by anything yet: {sorted(uncited, key=_ref_key)}")
        else:
            lines.append("Every PRD block is cited at least once.")
        return "\n".join(lines)


def _ref_key(ref: str) -> tuple[int, ...]:
    return tuple(int(p) for p in ref[1:].split("."))
