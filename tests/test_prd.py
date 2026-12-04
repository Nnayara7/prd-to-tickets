from prd_agent.prd import parse_prd


def test_parses_title_sections_and_refs(prd):
    assert prd.title == "Saved searches"
    assert [(b.ref, b.section) for b in prd.blocks] == [
        ("S1.1", "Problem"),
        ("S2.1", "Requirements"),
        ("S2.2", "Requirements"),
        ("S2.3", "Requirements"),
        ("S3.1", "Out of scope"),
    ]


def test_wrapped_bullet_is_joined(prd):
    assert prd.get("S2.2").text == "Users get an email when a new listing matches, at most once per day."


def test_render_shows_refs(prd):
    rendered = prd.render()
    assert "[S2.3] Free plan: up to 3 saved searches." in rendered
    assert rendered.startswith("# Saved searches")


def test_find_by_snippet(prd):
    assert prd.find("3 SAVED").ref == "S2.3"
    assert prd.find("nothing like this") is None


def test_text_before_first_heading_and_numbered_lists():
    prd = parse_prd("Intro line\n\n1. first\n2) second\n")
    assert prd.title == "Untitled PRD"
    assert [b.ref for b in prd.blocks] == ["S0.1", "S0.2", "S0.3"]
