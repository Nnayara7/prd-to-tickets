"""Tool definitions sent to Claude, and the dispatcher that executes them."""

from __future__ import annotations

import json
from typing import Any

from .backlog import ALLOWED_POINTS, BacklogBuilder, ToolError

_REFS = {
    "type": "array",
    "items": {"type": "string"},
    "description": "PRD block refs this item comes from, exactly as shown in brackets, e.g. ['S2.1', 'S2.3'].",
}


def _tool(name: str, description: str, properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


TOOLS: list[dict[str, Any]] = [
    _tool(
        "create_epic",
        "Create an epic: a user-facing outcome that groups related stories. Returns the epic id.",
        {
            "title": {"type": "string", "description": "Short outcome-oriented title."},
            "goal": {
                "type": "string",
                "description": "One or two sentences: what changes for the user when this epic ships.",
            },
            "prd_refs": _REFS,
        },
    ),
    _tool(
        "create_story",
        "Create a user story under an existing epic. Returns the story id, or an error explaining which rule was broken.",
        {
            "epic_id": {"type": "string", "description": "Id returned by create_epic, e.g. 'E1'."},
            "title": {"type": "string"},
            "user_story": {"type": "string", "description": "As a <persona>, I want <capability>, so that <benefit>."},
            "acceptance_criteria": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Testable criteria, ideally Given/When/Then. Include at least one edge or failure case.",
            },
            "priority": {
                "type": "string",
                "enum": ["P0", "P1", "P2", "P3"],
                "description": "As defined in your instructions: P0 = minimum path, P1 = launch, P2 = optional, P3 = later.",
            },
            "story_points": {
                "type": "integer",
                "enum": list(ALLOWED_POINTS),
                "description": f"Relative size. Anything bigger than {max(ALLOWED_POINTS)} must be split.",
            },
            "prd_refs": _REFS,
        },
    ),
    _tool(
        "flag_open_question",
        "Record an ambiguity, contradiction or missing decision in the PRD that the product owner must resolve. "
        "Use this instead of guessing.",
        {
            "question": {"type": "string"},
            "why_it_matters": {
                "type": "string",
                "description": "What would be built differently depending on the answer.",
            },
            "prd_refs": _REFS,
            "blocking": {
                "type": "boolean",
                "description": "True if stories cannot be estimated or started until this is answered.",
            },
        },
    ),
    _tool(
        "view_backlog",
        "Show the backlog built so far, including which PRD blocks are not cited by any epic, story or question yet.",
        {},
    ),
]


def run_tool(builder: BacklogBuilder, name: str, tool_input: dict[str, Any]) -> tuple[str, bool]:
    """Execute one tool call. Returns (content, is_error)."""
    try:
        if name == "create_epic":
            epic = builder.create_epic(**tool_input)
            return json.dumps({"epic_id": epic.id}), False
        if name == "create_story":
            story = builder.create_story(**tool_input)
            return json.dumps({"story_id": story.id}), False
        if name == "flag_open_question":
            q = builder.flag_open_question(**tool_input)
            return json.dumps({"question_id": q.id}), False
        if name == "view_backlog":
            return builder.summary(), False
        return f"Unknown tool {name!r}.", True
    except ToolError as e:
        return f"Error: {e}", True
    except TypeError as e:  # wrong/missing arguments
        return f"Error: invalid arguments for {name}: {e}", True
