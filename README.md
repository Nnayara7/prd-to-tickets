# prd-to-tickets

An agent that reads a product requirements document and produces the backlog an
engineering team can start on: **epics, right-sized user stories with testable
acceptance criteria, and the open questions the PRD forgot to answer**. Every
ticket cites the exact PRD lines it came from.

It ships with an **eval suite**, so changes to the prompt, model or tools are
measured instead of eyeballed.

```text
$ prd-agent evals/prds/webhook-retries.md
PRD: Reliable webhook delivery (15 blocks) → claude-opus-5-5, effort=high
  [turn  1] ✓ create_epic Events survive temporary endpoint outages
  [turn  1] ✓ create_epic Customers can see and fix delivery problems themselves
  ...
  [turn  2] ✓ create_story Retry retryable failures with exponential backoff
  [turn  2] ✓ create_story Deliver events to each endpoint in creation order
  ...
  [turn  3] ✓ flag_open_question Strict per-endpoint ordering (S4.2) conflicts with retries (S3.1/S3.3). If event A is
            retrying, are later events for that endpoint held until A succeeds or fails, possibly for days? ...
  [turn  3] ✓ flag_open_question S3.6 says customers can replay "any event", but delivery logs are kept for only
            30 days (S4.3). Can events older than 30 days be replayed? ...
  [turn  4] ✓ view_backlog

Done in 118s · 5 turns · 25 tool calls (0 rejected) · ~$0.34
4 epics · 13 stories · 53 points · 7 open questions (4 blocking)
```

One of the generated stories. The ordering requirement depends on an unanswered question, so
the acceptance criterion points at that question instead of guessing an answer:

```markdown
### E1-S4 · Deliver events to each endpoint in creation order
`P0` · `8 pts` · PRD S4.2

> As a Payflow customer, I want events for my endpoint delivered in the order they were created,
> so that my system never processes, say, a refund before the payment it refunds.

- [ ] Given events A then B are created for the same endpoint, when both are delivered successfully,
      then A's successful delivery finishes before B's first attempt starts.
- [ ] Given event A for an endpoint is waiting to retry, when B for the same endpoint becomes due,
      then B is handled under the head-of-line policy agreed in the open question (held behind A,
      or sent anyway), and a test covers that policy.
- [ ] Given events for different endpoints, when one endpoint is retrying, then delivery to the
      other endpoints is not delayed.
```

## Why

Turning a PRD into tickets is slow, and the expensive mistakes come from what the
document *doesn't* say: a vague "retry for a reasonable time", or two requirements
that contradict each other. This agent is meant to do the first draft and, more
importantly, surface those gaps before sprint planning instead of during it.

## How it works

```mermaid
flowchart LR
    A[PRD.md] --> B[parser<br/>numbers every block S3.2]
    B --> C{Claude agent loop}
    C -- create_epic / create_story /<br/>flag_open_question / view_backlog --> D[BacklogBuilder<br/>validates every call]
    D -- ok / error message --> C
    C --> E[backlog.md + backlog.json]
    E --> F[evals<br/>deterministic checks + LLM judge]
```

**Design decisions**

- **Rules live in code, not in the prompt.** Stories need ≥ 2 acceptance
  criteria, points must be 1/2/3/5/8, refs must exist in the PRD. When the model
  breaks a rule, the tool returns an error and the model corrects itself. Rules in
  code are unit-tested and can't be "forgotten" halfway through a long document.
- **Traceability through refs.** The parser labels each PRD block (`S3.2`) and the
  tools refuse uncited or unknown refs. That makes the output auditable and lets
  the evals measure coverage without an LLM.
- **"Flag, don't guess."** Ambiguities become explicit open questions with a
  *why it matters* and a *blocking* flag, instead of silent assumptions baked into
  stories.
- **A hand-written agent loop** (`src/prd_agent/agent.py`) instead of a framework:
  stop reasons, parallel tool calls, per-turn token usage, cost, prompt caching and
  refusal fallback are all visible in ~100 lines.
- **Strict tool schemas** (`strict: true`) so tool inputs always match the schema.

## Evals

`evals/` has three fictional PRDs (expense reports, saved searches, webhook
delivery). Each has two **planted ambiguities**, a list of must-cover
requirements and an out-of-scope list.

| Metric | How | What it catches |
|---|---|---|
| Coverage | must-cover requirements cited by ≥ 1 story | dropped requirements |
| Ambiguity recall | planted ambiguities cited by ≥ 1 open question | guessing instead of asking |
| Scope leaks | stories citing out-of-scope lines | building what wasn't asked |
| Judge (1–5) | LLM grades testability, sizing, faithfulness, priorities | vague criteria, giant stories |
| Rejected calls, turns, cost, latency | from the agent trace | regressions in efficiency |

```bash
python evals/run_evals.py                # all cases + judge
python evals/run_evals.py --repeats 3    # run-to-run variance
python evals/run_evals.py --no-judge --effort medium
```

### Baseline (2026-12-04)

`claude-opus-5-5`, effort `high`, judged by `claude-opus-5-5`, one run per case.

| PRD | Coverage | Ambiguity recall | Scope leaks | Judge (1–5) | Stories | Questions | Time | Cost |
|---|---|---|---|---|---|---|---|---|
| expense-reports | 1.00 | 1.00 | 0 | 3.50 | 14 | 6 | 103 s | $0.31 |
| saved-searches | 1.00 | 1.00 | 0 | 3.50 | 15 | 6 | 102 s | $0.31 |
| webhook-retries | 1.00 | 1.00 | 0 | 3.75 | 13 | 6 | 110 s | $0.34 |
| **mean** | **1.00** | **1.00** | **0** | **3.58** | | | | **$0.96 total** |

What this says:

- **The deterministic checks are saturated.** Every requirement was covered and every
  planted ambiguity was found, so these three cases can no longer tell a better version
  from a worse one. They need harder PRDs: longer, messier, with requirements scattered
  across sections.
- **The judge points at the same three weaknesses in every case.**
  - *Prioritisation* (3/5 in all three): requirements that the PRD lists explicitly,
    such as filters or analytics, were marked P1.
  - *Small invented scope* inside acceptance criteria, for example draft deletion or
    p95/p99 dashboards.
  - *8-point stories* that should be split, and criteria duplicated across stories.
- One run per case can't separate a real improvement from noise. Comparisons between
  versions use `--repeats 3`.

## Quickstart

```bash
git clone https://github.com/<you>/prd-to-tickets && cd prd-to-tickets
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

ant auth login            # or: export ANTHROPIC_API_KEY=...
prd-agent evals/prds/saved-searches.md -o out/
```

Outputs `out/saved-searches.backlog.md` (for humans) and `.backlog.json` (for importers).

```bash
pytest -q        # unit tests use a fake client: no API key, no cost
```

## Project layout

```
src/prd_agent/
  prd.py        Markdown → numbered blocks
  backlog.py    domain model + ticket rules
  tools.py      tool schemas + dispatcher
  agent.py      the agent loop, usage and cost tracking
  scoring.py    deterministic checks + LLM judge
  render.py     Markdown / JSON export
  cli.py
evals/          sample PRDs, cases.json, run_evals.py
tests/          unit tests (no network)
```

## Roadmap

- [ ] Export to GitHub Issues / Jira / Linear (dry-run by default)
- [ ] Incremental mode: diff a new PRD version against an existing backlog
- [ ] Expose the agent as an MCP server
- [ ] More eval PRDs, including real-world-style messy ones

## License

MIT
