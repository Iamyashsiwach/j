"""Checks a draft in code before a judge sees it. Anything unsupported becomes "judge decides"."""
from typing import Literal

from pydantic import BaseModel

from .cases import facts


class DraftFailed(Exception):
    """The model gave no usable draft. The judge should decide without one."""


class Draft(BaseModel):
    outcome: Literal["score_stands", "correct_score", "answered", "judge_decides"]
    ruling: str
    clause_id: str | None
    clause_quote: str | None
    evidence_ids: list[str]
    unsure_about: list[str]


def _flat(text):
    return " ".join(text.replace("’", "'").split()).lower()


def problems(draft, case, book):
    if draft.outcome == "judge_decides":
        # A bad citation is still shown to the judge, so check it if there is one.
        if not draft.clause_id:
            return []
    found = []
    known = {f["id"]: f for f in facts(case)}
    clause = book["by_id"].get(draft.clause_id or "")
    if clause is None:
        found.append("The cited clause is not in the rulebook.")
    elif len(draft.clause_quote or "") < 15 or _flat(draft.clause_quote) not in _flat(clause):
        found.append("The quote does not match the cited clause.")
    if any(i not in known for i in draft.evidence_ids):
        found.append("The draft cites evidence that does not exist.")
    if draft.outcome in ("score_stands", "correct_score") and not draft.evidence_ids:
        found.append("The draft changes or confirms a score without citing evidence.")
    if case["kind"] == "arrow_value" and draft.outcome != "judge_decides":
        if not any(known.get(i, {}).get("source") == "judge" for i in draft.evidence_ids):
            found.append("Only a judge can decide an arrow's value, and no judge's call is cited.")
    return found


def enforce(draft, case, book):
    """Return (draft safe to show, list of problems found)."""
    found = problems(draft, case, book)
    if not found:
        return draft, []
    return Draft(
        outcome="judge_decides",
        ruling="The draft ruling failed its checks and was withheld. Please decide from the evidence.",
        clause_id=None, clause_quote=None, evidence_ids=[],
        unsure_about=found,
    ), found
