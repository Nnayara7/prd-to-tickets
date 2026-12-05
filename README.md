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

One of the generated stories, from the v1 baseline (since v2, stories are capped at 5 points). The ordering requirement depends on an unanswered question, so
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
  criteria, points must be 1/2/3/5, refs must exist in the PRD. When the model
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

### Results: three prompt versions

`claude-opus-5-5` at effort `high`, judged by `claude-opus-5-5`. Each version ran
3 times on each of the 3 PRDs, so every number is a mean over 9 runs. All three versions
are graded with the **same, final judge rubric**: earlier versions were re-graded from
their stored backlogs with `evals/rejudge.py`.

| Version | Judge (1–5) | Prioritisation | Story size | Testable AC | Faithful | Scope leaks | P0 / P1 split | Cost / run |
|---|---|---|---|---|---|---|---|---|
| v1 baseline | 3.78 ± 0.15 | 3.56 | 3.89 | 3.67 | 4.00 | 3 | 78% / 22% | $0.39 |
| v2 | 3.42 ± 0.18 | **2.11** | 4.00 | 3.56 | 4.00 | 0 | 100% / 0% | $0.37 |
| **v3** | **3.86 ± 0.18** | **4.00** | 3.89 | 3.67 | 3.89 | 1 | 55% / 45% | $0.41 |

Coverage and ambiguity recall were 1.00 in every run of every version.
Cost per run includes the agent (~$0.33) and the judge (~$0.07).

**What happened**

1. **v1 baseline.** The judge's most consistent complaint was prioritisation: requirements
   the PRD lists explicitly had been marked P1.
2. **v2** told the agent that every listed requirement is P0. It also capped stories at
   5 points and banned scope invented inside acceptance criteria. Under the original judge
   it looked like an improvement (3.56 → 3.69). The agent now marked *everything* P0, and
   the judge criticised that too: "no signal for sequencing or cutting scope".
3. **The real problem was the rubric.** The judge asked whether "P0 matches what the PRD
   needs for launch". That reads as both "every launch requirement is P0" and "P0 is the
   critical path", so the agent could not satisfy it either way. `PRIORITY_DEFINITION` now
   defines P0–P3 once, and the agent prompt and the judge rubric both use it. A unit test
   keeps them in sync.
4. **Re-graded with that rubric**, v2 drops *below* the baseline (prioritisation 2.11).
   It had been optimised against an ambiguous judge.
5. **v3** keeps v2's other changes and adopts the shared definition. Prioritisation goes
   from 3.56 to 4.00, and P0 shrinks to the minimum path.

**Takeaways**

- The overall gain from v1 to v3 (+0.08) is within run-to-run noise. The prioritisation
  gain (+0.44) is the one that is clearly real.
- **An LLM judge is a spec, and it needs the same review as the prompt it grades.**
  Without the re-grade, v2 would have shipped as an "improvement".
- The 5-point cap never fired: the agent followed it from the prompt alone, with no
  rejected tool calls. The rule stays in code as a guardrail.
- What the judge still flags in v3: some P0 stories have acceptance criteria that depend
  on a P1 story.
- The deterministic checks are saturated on these PRDs. A harder eval case is next on the
  roadmap.

## Quickstart

```bash
git clone https://github.com/Nnayara7/prd-to-tickets && cd prd-to-tickets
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
- [ ] A harder eval PRD: long, messy, requirements scattered across sections (the current checks are saturated)
- [ ] Catch P0 stories whose criteria depend on P1 stories, deterministically

## License

MIT
