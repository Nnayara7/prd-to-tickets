import pytest
from conftest import FakeClient, response, text, tool_use

from prd_agent.agent import AgentError, run_agent

STORY = dict(
    epic_id="E1",
    title="Save a search",
    user_story="As a buyer, I want to save a search, so that I can rerun it.",
    acceptance_criteria=["happy path", "edge case"],
    priority="P0",
    story_points=3,
    prd_refs=["S2.1"],
)


def test_full_loop_builds_backlog_and_recovers_from_rejected_call(prd):
    client = FakeClient(
        [
            response([tool_use("t1", "create_epic", {"title": "Saved searches", "goal": "g", "prd_refs": ["S2.1"]})]),
            # two parallel calls: one breaks a rule, one is fine
            response(
                [
                    tool_use("t2", "create_story", {**STORY, "story_points": 13}),
                    tool_use(
                        "t3",
                        "flag_open_question",
                        {"question": "Timezone?", "why_it_matters": "x", "prd_refs": ["S2.2"], "blocking": False},
                    ),
                ]
            ),
            response([tool_use("t4", "create_story", STORY)]),
            response([text("Built 1 epic.")], stop_reason="end_turn"),
        ]
    )
    result = run_agent(prd, client=client)

    assert [s.id for s in result.backlog.stories] == ["E1-S1"]
    assert len(result.backlog.open_questions) == 1
    assert result.summary == "Built 1 epic."
    assert result.turns == 4
    assert result.tool_errors == 1
    assert result.usage.cache_read_input_tokens == 4000

    # both results of the parallel turn go back in ONE user message, in order
    third_request = client.requests[2]["messages"]
    results = third_request[-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["t2", "t3"]
    assert results[0]["is_error"] and "Split it" in results[0]["content"]
    assert not results[1]["is_error"]


def test_request_shape(prd):
    client = FakeClient([response([text("done")], stop_reason="end_turn")])
    run_agent(prd, client=client, effort="medium")
    req = client.requests[0]
    assert req["model"] == "claude-opus-5-5"
    assert req["output_config"] == {"effort": "medium"}
    assert req["fallbacks"] == "default"
    assert all(t["strict"] for t in req["tools"])
    assert "[S2.1]" in req["messages"][0]["content"]


def test_refusal_raises(prd):
    client = FakeClient([response([], stop_reason="refusal")])
    with pytest.raises(AgentError, match="declined"):
        run_agent(prd, client=client)


def test_turn_limit(prd):
    looping = [response([tool_use(f"t{i}", "view_backlog", {})]) for i in range(3)]
    with pytest.raises(AgentError, match="within 3 turns"):
        run_agent(prd, client=FakeClient(looping), max_turns=3)
