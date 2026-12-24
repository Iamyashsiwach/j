"""Score the agent on the answered cases: python -m desk.evaluate [case ids]

Calls the model at least 5 times per case, so it can cost money.
"""
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import agent, cases, rules


def grade(expected, result):
    """right, cautious (handed over a case it could settle), wrong (ruled incorrectly) or failed."""
    if result is None:
        return "failed"
    draft = result["draft"]
    if draft["outcome"] == expected["outcome"]:
        if draft["outcome"] == "judge_decides" or draft["clause_id"] in expected["clauses"]:
            return "right"
        return "wrong"
    return "cautious" if draft["outcome"] == "judge_decides" else "wrong"


async def main(ids):
    book = rules.load()
    all_cases = cases.load(book)
    if unknown := [i for i in ids if i not in all_cases]:
        raise SystemExit(f"No such case: {', '.join(unknown)}")
    chosen = [all_cases[i] for i in ids] if ids else list(all_cases.values())
    if not book["demo"] and book["version"] != cases.BOOK3_EDITION:
        raise SystemExit(f"The answers are for the {cases.BOOK3_EDITION} edition of Book 3, not {book['version']}.")
    missing = {i for c in chosen for i in c["expected"]["clauses"]} - set(book["by_id"])
    if missing:
        raise SystemExit(f"The rulebook is missing clauses the answers cite: {sorted(missing)}. Import it again.")
    client, slots = agent.make_client(), asyncio.Semaphore(3)
    if agent.is_groq(client):
        slots = asyncio.Semaphore(1)  # one case at a time suits the free plan

    async def one(case):
        async with slots:
            result, error = None, None
            try:
                result = await agent.draft_ruling(case, book, client)
            except agent.DraftFailed as e:
                error = str(e)
        row = {"id": case["id"], "grade": grade(case["expected"], result), "expected": case["expected"], "result": result, "error": error}
        print(f"{row['grade']:9} {case['id']} {case['title']}" + (f" ({error})" if error else ""))
        if row["grade"] in ("wrong", "cautious"):
            d, want = result["draft"], case["expected"]
            print(f"          got {d['outcome']} citing {d['clause_id']}, expected {want['outcome']} citing {want['clauses']}")
            print(f"          ruling: {d['ruling']} unsure: {d['unsure_about']}")
        return row

    rows = await asyncio.gather(*map(one, chosen))
    counts = {g: sum(r["grade"] == g for r in rows) for g in ("right", "cautious", "wrong", "failed")}
    tokens = {k: sum(r["result"]["usage"][k] for r in rows if r["result"]) for k in ("input", "output")}
    print(agent.model(), counts, tokens)
    Path("results").mkdir(exist_ok=True)
    out = Path("results") / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
    out.write_text(json.dumps({"model": agent.model(), "counts": counts, "tokens": tokens, "rows": rows}, indent=1))
    print(f"Saved {out}")
    return 1 if counts["wrong"] or counts["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
