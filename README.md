# Tournament Desk

Archery judges settle score disputes quickly, with the rulebook in one hand. Tournament Desk gathers the
evidence, finds the clause and drafts a ruling. **The judge always decides.**

> **Status:** first version. It has not been run against a live Claude model yet, so there are no accuracy
> figures. The bundled demo rulebook is invented and is not World Archery rules.

## How it works

```
dispute ──┬─> rule finder         (rulebook tools only)  ──┐
          └─> evidence gatherer   (case tools only)      ──┴─> lead ─> checks in code ─> judge
```

| Production question | How it is answered here |
|---|---|
| Is the information reliable? | Agents return ids. Code supplies the original text and checks every quote. |
| Does the work get done dependably? | Separate read-only MCP tools per agent, typed outputs, and any failure falls back to the judge. |
| Can it be trusted? | 30 answered cases for World Archery Book 3, judge sign-off, and a log the app cannot edit or delete from. |

Safeguards enforced in code, not only in prompts:
- No tool can change a score.
- A ruling with a missing clause, an altered quote or invented evidence is withheld.
- A ruling on an arrow's value is withheld unless it cites a judge's own record.
- Totals are added up by code.

## Run it

```bash
uv sync
uv run python -m desk.web     # http://localhost:8000
uv run pytest
```

You can browse cases and record decisions without a model. To draft rulings, set `DESK_MODEL`:

| Provider | Settings |
|---|---|
| Amazon Bedrock (default) | AWS credentials, `AWS_REGION` (default `ap-south-1`), `DESK_MODEL` = a Claude inference profile id |
| Claude API | `ANTHROPIC_API_KEY`, `DESK_MODEL` = a Claude model id |
| Groq (not Claude, has a free plan) | `GROQ_API_KEY`, `DESK_MODEL` = a Groq model with strict structured outputs, such as `openai/gpt-oss-120b` |

## Measure it

```bash
export DESK_RULEBOOK=data/rulebook.local.json   # your imported Book 3, see below
uv run python -m desk.evaluate B01 B03 B14   # a few cases
uv run python -m desk.evaluate            # all 30, at least 150 model calls
```

To run it on GitHub instead, add a `GROQ_API_KEY` or `ANTHROPIC_API_KEY` repository secret, then start the **evaluate** workflow from
the Actions tab. It downloads Book 3 for that run only and never runs by itself.

Groq's free plan covers a handful of cases a day, not all 30, and its results say nothing about Claude.

Each case is graded **right**, **cautious** (handed to the judge when a ruling was possible), **wrong** or
**failed**. Wrong is the number that matters most.

`data/cases.book3.json` holds the 30 Book 3 cases. Each answer gives clause numbers and a short reason, and none
has been reviewed by a judge yet. Without `DESK_RULEBOOK`, the app and eval use the demo rulebook and its own cases.

## Use a real rulebook

Rulebooks are copyrighted, so bring your own PDF. The import stays on your machine (git ignores it).

```bash
uv run python -m desk.rules Book_3.pdf 2026-01-27
DESK_RULEBOOK=data/rulebook.local.json uv run python -m desk.web
```

Checked on the 2026-01-27 edition of World Archery Book 3 (150 clauses), which is the edition the answers are
written for. Spot-check any other edition.

## Not included yet

- **Sign-in:** the web page only answers on your own machine, and judges type their name.
- **AWS deployment:** `agentcore_app.py` is the AgentCore Runtime entrypoint. There is no infrastructure code.
- **Live tournament data:** cases come from the files in `data/`.
