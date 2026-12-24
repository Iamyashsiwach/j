"""Dispute cases and the numbered facts the agents and the judge see."""
import json

from .rules import DATA


BOOK3_EDITION = "2026-01-27"  # the edition the Book 3 answers were written against


def load(book):
    name = "cases.demo.json" if book["demo"] else "cases.book3.json"
    return {c["id"]: c for c in json.loads((DATA / name).read_text())}


def facts(case):
    """Every piece of evidence with an id. Code does the adding up here, not the model."""
    out = []
    for e in case["scorecard"]:
        out.append({
            "id": f"end-{e['end']}",
            "source": "card",
            "text": f"End {e['end']}: arrows {', '.join(map(str, e['arrows']))}. "
                    f"Written total {e['written_total']}. Calculated total {sum(e['arrows'])}.",
        })
    for n, e in enumerate(case["events"], 1):
        out.append({"id": f"event-{n}", "source": e["source"], "text": e["text"]})
    return out
