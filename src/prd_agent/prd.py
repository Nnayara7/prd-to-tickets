"""Load a Markdown PRD and give every requirement-sized block a stable reference.

The agent must cite these references (e.g. ``S3.2``) on every epic and story it
creates. That is what makes the output auditable ("where in the PRD did this
story come from?") and what lets the evals measure coverage deterministically.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*\S)\s*$")


@dataclass(frozen=True)
class Block:
    ref: str
    section: str
    text: str


@dataclass
class PRD:
    title: str
    blocks: list[Block] = field(default_factory=list)

    @property
    def refs(self) -> set[str]:
        return {b.ref for b in self.blocks}

    def get(self, ref: str) -> Block | None:
        return next((b for b in self.blocks if b.ref == ref), None)

    def find(self, snippet: str) -> Block | None:
        """Return the first block whose text contains ``snippet`` (case-insensitive)."""
        needle = snippet.lower()
        return next((b for b in self.blocks if needle in b.text.lower()), None)

    def render(self) -> str:
        """The PRD as the model sees it: one block per line, each with its ref."""
        lines = [f"# {self.title}"]
        current = None
        for b in self.blocks:
            if b.section != current:
                current = b.section
                lines += ["", f"## {current}"]
            lines.append(f"[{b.ref}] {b.text}")
        return "\n".join(lines).strip() + "\n"


def parse_prd(markdown: str) -> PRD:
    """Split Markdown into sections (headings) and blocks (bullets or paragraphs).

    Section ``n`` is the n-th heading below the title; block ``m`` in it gets
    the ref ``S{n}.{m}``. Text before the first heading lands in section ``S0``.
    """
    title = "Untitled PRD"
    section_idx, section_name = 0, "Overview"
    block_idx = 0
    blocks: list[Block] = []
    paragraph: list[str] = []

    def flush_paragraph() -> None:
        nonlocal block_idx
        if paragraph:
            block_idx += 1
            text = " ".join(s.strip() for s in paragraph)
            blocks.append(Block(f"S{section_idx}.{block_idx}", section_name, text))
            paragraph.clear()

    saw_title = False
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if m := _HEADING.match(line):
            flush_paragraph()
            if len(m.group(1)) == 1 and not saw_title:
                title, saw_title = m.group(2), True
                continue
            section_idx += 1
            section_name, block_idx = m.group(2), 0
        elif m := _BULLET.match(line):
            flush_paragraph()
            block_idx += 1
            blocks.append(Block(f"S{section_idx}.{block_idx}", section_name, m.group(1)))
        elif not line.strip():
            flush_paragraph()
        elif blocks and not paragraph and raw.startswith(("  ", "\t")):
            # continuation line of a wrapped bullet
            last = blocks.pop()
            blocks.append(Block(last.ref, last.section, f"{last.text} {line.strip()}"))
        else:
            paragraph.append(line)
    flush_paragraph()
    return PRD(title=title, blocks=blocks)


def load_prd(path: str | Path) -> PRD:
    return parse_prd(Path(path).read_text(encoding="utf-8"))
