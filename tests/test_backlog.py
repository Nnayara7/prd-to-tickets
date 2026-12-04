import pytest

from prd_agent.backlog import BacklogBuilder, ToolError

GOOD_STORY = dict(
    title="Save a search",
    user_story="As a buyer, I want to save a search, so that I can rerun it.",
    acceptance_criteria=["Given a search, when I save it, then it appears in my list", "Names must be unique"],
    priority="P0",
    story_points=3,
    prd_refs=["S2.1"],
)


@pytest.fixture
def builder(prd):
    b = BacklogBuilder(prd)
    b.create_epic("Saved searches", "Users can save searches.", ["S2.1"])
    return b


def test_story_ids_are_scoped_to_epic(builder):
    assert builder.create_story(epic_id="E1", **GOOD_STORY).id == "E1-S1"
    assert builder.create_story(epic_id="E1", **{**GOOD_STORY, "title": "Other"}).id == "E1-S2"


@pytest.mark.parametrize(
    "change, message",
    [
        ({"prd_refs": ["S9.9"]}, "Unknown PRD refs"),
        ({"prd_refs": []}, "at least one PRD block"),
        ({"acceptance_criteria": ["only one"]}, "at least 2"),
        ({"acceptance_criteria": ["one", "  "]}, "at least 2"),
        ({"story_points": 13}, "Split it"),
        ({"story_points": 8}, "Split it"),
        ({"story_points": 4}, "must be one of"),
    ],
)
def test_story_rules(builder, change, message):
    with pytest.raises(ToolError, match=message):
        builder.create_story(epic_id="E1", **{**GOOD_STORY, **change})


def test_unknown_epic(builder):
    with pytest.raises(ToolError, match="Existing epics: \\['E1'\\]"):
        builder.create_story(epic_id="E7", **GOOD_STORY)


def test_duplicate_epic_title(builder):
    with pytest.raises(ToolError, match="already exists"):
        builder.create_epic("saved searches ", "dup", ["S2.1"])


def test_coverage_and_summary(builder):
    builder.flag_open_question("Which timezone for 'once per day'?", "Changes the scheduler", ["S2.2"], False)
    cited, uncited = builder.coverage()
    assert cited == {"S2.1", "S2.2"}
    assert uncited == {"S1.1", "S2.3", "S3.1"}
    assert "not cited by anything yet: ['S1.1', 'S2.3', 'S3.1']" in builder.summary()


def test_refs_are_deduplicated(builder):
    epic = builder.create_epic("Limits", "Plan limits", ["S2.3", "S2.3"])
    assert epic.prd_refs == ["S2.3"]
