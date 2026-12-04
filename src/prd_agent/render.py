"""Export a backlog as Markdown (for humans) or JSON (for importers)."""

from __future__ import annotations

from .backlog import Backlog


def to_markdown(backlog: Backlog) -> str:
    out = [f"# Backlog: {backlog.prd_title}", ""]
    points = sum(s.story_points for s in backlog.stories)
    out.append(
        f"{len(backlog.epics)} epics · {len(backlog.stories)} stories · {points} points · "
        f"{len(backlog.open_questions)} open questions"
    )
    if backlog.open_questions:
        out += ["", "## Open questions", ""]
        for q in backlog.open_questions:
            flag = " **(blocking)**" if q.blocking else ""
            out.append(
                f"- **{q.id}**{flag} {q.question}  \n  _Why it matters:_ {q.why_it_matters} · refs {', '.join(q.prd_refs)}"
            )
    for e in backlog.epics:
        out += ["", f"## {e.id} · {e.title}", "", e.goal, "", f"_PRD: {', '.join(e.prd_refs)}_"]
        for s in (s for s in backlog.stories if s.epic_id == e.id):
            out += [
                "",
                f"### {s.id} · {s.title}",
                "",
                f"`{s.priority}` · `{s.story_points} pts` · PRD {', '.join(s.prd_refs)}",
                "",
                f"> {s.user_story}",
                "",
                "**Acceptance criteria**",
                "",
                *[f"- [ ] {c}" for c in s.acceptance_criteria],
            ]
    return "\n".join(out) + "\n"


def to_json(backlog: Backlog) -> str:
    return backlog.model_dump_json(indent=2)
