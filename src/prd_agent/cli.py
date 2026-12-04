"""Command line: ``prd-agent path/to/prd.md -o out/``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import anthropic

from .agent import DEFAULT_MODEL, AgentError, ToolCall, run_agent
from .prd import load_prd
from .render import to_json, to_markdown


def _print_call(call: ToolCall) -> None:
    mark = "✗" if call.is_error else "✓"
    label = call.input.get("title") or call.input.get("question") or ""
    print(f"  [turn {call.turn:>2}] {mark} {call.name} {label}".rstrip(), file=sys.stderr)
    if call.is_error:
        print(f"           {call.result}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="prd-agent", description="Turn a PRD into epics, stories and open questions.")
    p.add_argument("prd", type=Path, help="Markdown PRD file")
    p.add_argument("-o", "--out", type=Path, default=Path("out"), help="output directory (default: out/)")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("-q", "--quiet", action="store_true", help="don't print each tool call")
    args = p.parse_args(argv)

    prd = load_prd(args.prd)
    print(f"PRD: {prd.title} ({len(prd.blocks)} blocks) → {args.model}, effort={args.effort}", file=sys.stderr)

    try:
        result = run_agent(prd, model=args.model, effort=args.effort, on_tool_call=None if args.quiet else _print_call)
    except AgentError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except anthropic.AuthenticationError:
        print("error: no valid credentials. Run `ant auth login` or set ANTHROPIC_API_KEY.", file=sys.stderr)
        return 1
    except anthropic.APIConnectionError:
        print("error: could not reach the Claude API.", file=sys.stderr)
        return 1
    except anthropic.APIStatusError as e:
        print(f"error: API returned {e.status_code}: {e.message}", file=sys.stderr)
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    stem = args.prd.stem
    (args.out / f"{stem}.backlog.md").write_text(to_markdown(result.backlog), encoding="utf-8")
    (args.out / f"{stem}.backlog.json").write_text(to_json(result.backlog), encoding="utf-8")

    u = result.usage
    cost = f"${result.cost_usd:.3f}" if result.cost_usd is not None else "n/a"
    print(
        f"\nDone in {result.seconds:.0f}s · {result.turns} turns · {len(result.trace)} tool calls "
        f"({result.tool_errors} rejected) · input {u.input_tokens:,} · cache write "
        f"{u.cache_creation_input_tokens:,} · cache read {u.cache_read_input_tokens:,} · "
        f"output {u.output_tokens:,} tokens · ~{cost}",
        file=sys.stderr,
    )
    print(f"Wrote {args.out / stem}.backlog.md and .json\n", file=sys.stderr)
    print(result.summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
