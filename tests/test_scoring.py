import json
from pathlib import Path

import pytest

from prd_agent.backlog import BacklogBuilder
from prd_agent.prd import load_prd
from prd_agent.scoring import deterministic_checks

EVALS = Path(__file__).parent.parent / "evals"
CASES = json.loads((EVALS / "cases.json").read_text())

CASE = {
    "must_cover": ["save a search", "email when a new listing", "Free plan"],
    "out_of_scope": ["Push notifications"],
    "planted_ambiguities": [{"snippet": "once per day"}],
}


def _story(builder, refs, title):
    builder.create_story("E1", title, "As a user...", ["a", "b"], "P1", 2, refs)


def test_checks(prd):
    b = BacklogBuilder(prd)
    b.create_epic("Searches", "g", ["S2.1"])
    _story(b, ["S2.1"], "save")
    _story(b, ["S2.2"], "email")
    _story(b, ["S3.1"], "push")  # out of scope
    b.flag_open_question("Timezone?", "x", ["S2.2"], False)

    checks = deterministic_checks(prd, b.backlog, CASE)
    assert checks.coverage == pytest.approx(2 / 3)
    assert checks.missed == ["Free plan"]
    assert checks.ambiguity_recall == 1.0
    assert checks.scope_leaks == ["E1-S3"]


def test_bad_snippet_fails_loudly(prd):
    with pytest.raises(ValueError, match="not found"):
        deterministic_checks(prd, BacklogBuilder(prd).backlog, {**CASE, "must_cover": ["no such text"]})


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_eval_cases_match_their_prds(case):
    """Editing a PRD must not silently break its eval case."""
    prd = load_prd(EVALS / case["prd"])
    snippets = case["must_cover"] + case["out_of_scope"] + [a["snippet"] for a in case["planted_ambiguities"]]
    for s in snippets:
        assert prd.find(s), f"{case['id']}: {s!r} not found"
    # each must-cover snippet points at a distinct requirement
    refs = [prd.find(s).ref for s in case["must_cover"]]
    assert len(refs) == len(set(refs))
