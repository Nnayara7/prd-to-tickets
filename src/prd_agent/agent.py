"""The agent loop: Claude calls tools until the backlog is done.

The loop is written by hand (rather than with the SDK's beta tool runner) so every
step is visible: stop reasons, token usage per turn, cost, and a trace of tool
calls that the CLI and the evals both consume.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import anthropic

from .backlog import Backlog, BacklogBuilder
from .prd import PRD
from .prompts import SYSTEM_PROMPT
from .tools import TOOLS, run_tool

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# USD per million tokens: (input, output, cache write, cache read).
PRICING: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.00, 20.00, 5.00, 0.20),
}


class AgentError(RuntimeError):
    pass


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0

    def add(self, u: Any) -> None:
        self.input_tokens += getattr(u, "input_tokens", 0) or 0
        self.output_tokens += getattr(u, "output_tokens", 0) or 0
        self.cache_creation_input_tokens += getattr(u, "cache_creation_input_tokens", 0) or 0
        self.cache_read_input_tokens += getattr(u, "cache_read_input_tokens", 0) or 0

    def cost_usd(self, model: str) -> float | None:
        if model not in PRICING:
            return None
        p_in, p_out, p_write, p_read = PRICING[model]
        return (
            self.input_tokens * p_in
            + self.output_tokens * p_out
            + self.cache_creation_input_tokens * p_write
            + self.cache_read_input_tokens * p_read
        ) / 1_000_000


@dataclass
class ToolCall:
    turn: int
    name: str
    input: dict[str, Any]
    result: str
    is_error: bool


@dataclass
class RunResult:
    backlog: Backlog
    summary: str
    model: str
    turns: int
    usage: Usage
    seconds: float
    trace: list[ToolCall] = field(default_factory=list)

    @property
    def cost_usd(self) -> float | None:
        return self.usage.cost_usd(self.model)

    @property
    def tool_errors(self) -> int:
        return sum(c.is_error for c in self.trace)


EventHandler = Callable[[ToolCall], None]


def run_agent(
    prd: PRD,
    *,
    client: anthropic.Anthropic | None = None,
    model: str = DEFAULT_MODEL,
    effort: str = "high",
    max_turns: int = 40,
    on_tool_call: EventHandler | None = None,
) -> RunResult:
    client = client or anthropic.Anthropic()
    builder = BacklogBuilder(prd)
    usage = Usage()
    trace: list[ToolCall] = []
    started = time.monotonic()

    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": f"Here is the PRD. Turn it into a backlog.\n\n<prd>\n{prd.render()}</prd>",
        }
    ]

    for turn in range(1, max_turns + 1):
        response = client.beta.messages.create(
            model=model,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
            output_config={"effort": effort},
            # Re-cache the growing conversation each turn: the PRD and earlier turns
            # are read back at ~5% of the input price instead of full price.
            cache_control={"type": "ephemeral"},
            # If a safety classifier declines, retry on Anthropic's recommended model.
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
        usage.add(response.usage)

        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            raise AgentError(f"Model declined the request: {details}")
        if response.stop_reason == "max_tokens":
            raise AgentError("Response hit max_tokens before finishing a tool call.")

        # Keep the full content (thinking blocks included) so the next turn is valid.
        messages.append({"role": "assistant", "content": response.content})

        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if not tool_uses:
            summary = "\n".join(b.text for b in response.content if b.type == "text").strip()
            return RunResult(
                backlog=builder.backlog,
                summary=summary,
                model=model,
                turns=turn,
                usage=usage,
                seconds=time.monotonic() - started,
                trace=trace,
            )

        results = []
        for block in tool_uses:
            content, is_error = run_tool(builder, block.name, dict(block.input))
            call = ToolCall(turn, block.name, dict(block.input), content, is_error)
            trace.append(call)
            if on_tool_call:
                on_tool_call(call)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": is_error})
        # All results for one assistant turn go back in a single user message.
        messages.append({"role": "user", "content": results})

    raise AgentError(f"Agent did not finish within {max_turns} turns.")
