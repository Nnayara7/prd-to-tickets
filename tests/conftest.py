from types import SimpleNamespace

import pytest

from prd_agent.prd import parse_prd

SAMPLE = """\
# Saved searches

## Problem
Users repeat the same search every day.

## Requirements
- Users can save a search with a name.
- Users get an email when a new listing matches,
  at most once per day.
- Free plan: up to 3 saved searches.

## Out of scope
- Push notifications.
"""


@pytest.fixture
def prd():
    return parse_prd(SAMPLE)


def tool_use(id, name, input):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input)


def text(t):
    return SimpleNamespace(type="text", text=t)


def response(content, stop_reason="tool_use"):
    usage = SimpleNamespace(
        input_tokens=100, output_tokens=50, cache_creation_input_tokens=0, cache_read_input_tokens=1000
    )
    return SimpleNamespace(content=content, stop_reason=stop_reason, usage=usage, stop_details=None)


class FakeClient:
    """Plays back scripted responses and records every request."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        # snapshot: the agent keeps mutating the same messages list
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        return self._responses.pop(0)
