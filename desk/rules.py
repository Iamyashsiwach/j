"""Load, search and import a rulebook. A rulebook is a list of numbered clauses."""
import json
import os
import re
import sys
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
STOP = set("a an and are as at be by can do does for from has have how i if in is it may me my of on or the to was what when which who with".split())


def load(path=None):
    path = path or os.environ.get("DESK_RULEBOOK") or DATA / "rulebook.demo.json"
    book = json.loads(Path(path).read_text())
    book["by_id"] = {c["id"]: c["text"] for c in book["clauses"]}
    return book


def words(text):
    # Dropping a plural "s" is enough for "arrows" to match "arrow".
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP}


# ponytail: word overlap over every clause; swap for BM25 if a full rulebook ranks poorly.
def search(book, query, limit=6):
    q = words(query)
    scored = [(len(q & words(c["text"])), c) for c in book["clauses"]]
    return [c for score, c in sorted(scored, key=lambda s: -s[0]) if score][:limit]


def split_clauses(text):
    """Split rulebook text at line-leading numbers such as 14.2.1."""
    text = re.sub(r"(?m)^.*\.{6,}.*$", "", text)  # contents page lines
    text = re.sub(r"(?im)^\s*book \d+\s*\n[^\n]*\n\s*version [^\n]*page \d+ of \d+\s*$", "", text)
    text = re.sub(r"(?m)^\s*CHAPTER \d+[^\n]*$", "", text)
    # Join a cross-reference that wraps, such as "Article\n3.12", so it is not read as a new clause.
    text = re.sub(r"(?i)\b(articles?|book \d+,)\s*\n\s*(?=\d)", r"\1 ", text)
    parts = re.split(r"(?m)^\s*(\d+(?:\.\d+)+)\.?\s+", text)
    clauses = {}
    for cid, body in zip(parts[1::2], parts[2::2]):
        body = " ".join(body.split())
        # The contents page repeats every number, so keep the longest text.
        if len(body) > len(clauses.get(cid, "")):
            clauses[cid] = body
    return [{"id": k, "text": v} for k, v in clauses.items()]


def import_pdf(pdf, version, out=DATA / "rulebook.local.json"):
    from pypdf import PdfReader

    clauses = split_clauses("\n".join(p.extract_text() for p in PdfReader(pdf).pages))
    if len(clauses) < 20:
        raise SystemExit(f"Only found {len(clauses)} clauses, so nothing was saved. Is this a rulebook PDF?")
    book = {"title": Path(pdf).stem, "version": version, "demo": False, "clauses": clauses}
    Path(out).write_text(json.dumps(book, indent=1, ensure_ascii=False))
    print(f"Saved {len(clauses)} clauses to {out}. Spot-check a few against the PDF before relying on them.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: python -m desk.rules RULEBOOK.pdf VERSION")
    import_pdf(sys.argv[1], sys.argv[2])
