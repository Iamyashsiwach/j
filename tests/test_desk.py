import asyncio
import json
import re
import sqlite3

import anthropic
import groq
import httpx
import httpx2
import pytest
from starlette.testclient import TestClient

from desk import agent, cases, evaluate, log, rules
from desk.check import Draft, enforce

BOOK = rules.load()
CASES, BOOK3 = cases.load(BOOK), cases.load({"demo": False})
QUOTE = "a recorded arrow value may not be changed unless a judge had approved the correction"


def draft(**kw):
    base = dict(outcome="score_stands", ruling="Stands.", clause_id="D-5", clause_quote=QUOTE,
                evidence_ids=["end-4"], unsure_about=[])
    return Draft(**{**base, **kw})


def test_supported_draft_passes():
    assert enforce(draft(), CASES["01"], BOOK) == (draft(), [])


@pytest.mark.parametrize("bad", [
    dict(clause_id="D-99"),
    dict(clause_id=None, clause_quote=None),
    dict(clause_quote="an arrow value may always be changed"),
    dict(clause_quote="arrow"),
    dict(evidence_ids=[]),
    dict(evidence_ids=["event-99"]),
])
def test_unsupported_draft_goes_to_the_judge(bad):
    safe, found = enforce(draft(**bad), CASES["01"], BOOK)
    assert safe.outcome == "judge_decides" and found and safe.ruling != "Stands."


def test_arrow_value_needs_a_judges_record():
    quote = dict(clause_id="D-2", clause_quote="The judge's call on an arrow's value is final.")
    line_arrow, called = CASES["03"], CASES["09"]
    assert enforce(draft(**quote, evidence_ids=["event-2"]), line_arrow, BOOK)[0].outcome == "judge_decides"
    assert enforce(draft(**quote, evidence_ids=["event-1"]), called, BOOK)[1] == []


def test_answer_key_is_consistent():
    for c in CASES.values():
        assert all(i in BOOK["by_id"] for i in c["expected"]["clauses"]), c["id"]
        assert c["expected"]["clauses"] or c["expected"]["outcome"] == "judge_decides"
        assert "expected" not in json.dumps(cases.facts(c))


def test_book3_answers_are_usable():
    assert len(BOOK3) == 30
    assert not set(BOOK3) & set(CASES)  # both sets share one decision log
    for c in BOOK3.values():
        want = c["expected"]
        assert want["why"] and all(re.fullmatch(r"\d+(\.\d+)+", i) for i in want["clauses"]), c["id"]
        assert want["clauses"] or want["outcome"] == "judge_decides"
        if c["kind"] == "arrow_value" and want["outcome"] != "judge_decides":
            assert any(e["source"] == "judge" for e in c["events"]), c["id"]  # else check.py withholds it


def test_eval_refuses_another_edition(monkeypatch, tmp_path):
    book = tmp_path / "b.json"
    monkeypatch.setenv("DESK_RULEBOOK", str(book))
    for version, error in (("2020-01-01", "edition"), (cases.BOOK3_EDITION, "missing clauses")):
        book.write_text(json.dumps({"title": "t", "version": version, "demo": False, "clauses": []}))
        with pytest.raises(SystemExit, match=error):
            asyncio.run(evaluate.main([]))


def test_eval_explains_a_wrong_ruling(monkeypatch, tmp_path, capsys):
    async def wrong(case, book, client):
        return {"draft": draft(outcome="correct_score").model_dump(), "usage": {"input": 1, "output": 1}}
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("DESK_MODEL", "test")
    monkeypatch.setattr(agent, "draft_ruling", wrong)
    monkeypatch.chdir(tmp_path)
    assert asyncio.run(evaluate.main(["01"])) == 1
    assert "got correct_score citing D-5, expected score_stands" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="No such case: 99"):
        asyncio.run(evaluate.main(["99"]))


def test_import_keeps_clause_text_over_contents_page():
    text = "14.2 SCORING .......... 19\n14.2 Scoring\n14.2.1 Lines\n14.2 Scoring is done\nin pairs.\n14.2.1. A shaft touching the line scores higher."
    assert rules.split_clauses(text) == [
        {"id": "14.2", "text": "Scoring is done in pairs."},
        {"id": "14.2.1", "text": "A shaft touching the line scores higher."},
    ]


def test_import_ignores_page_headers_and_wrapped_references():
    text = ("9.1. Appeals follow Book 2, Article\n3.12. Jury of Appeal.\nBOOK 3 \nTARGET ARCHERY \n"
            "Version 2026  Page 2 of 9 \nCHAPTER 10 SHOOTING\n10.1. Shoot.")
    assert rules.split_clauses(text) == [
        {"id": "9.1", "text": "Appeals follow Book 2, Article 3.12. Jury of Appeal."}, {"id": "10.1", "text": "Shoot."}]


def test_grading_separates_wrong_from_cautious():
    want = {"outcome": "score_stands", "clauses": ["D-5"]}
    def g(**kw): return evaluate.grade(want, {"draft": draft(**kw).model_dump()})
    assert [g(), g(outcome="judge_decides"), g(outcome="correct_score"), g(clause_id="D-1")] == ["right", "cautious", "wrong", "wrong"]
    assert evaluate.grade(want, None) == "failed"


def fake_claude(seen, final, stop="end_turn"):
    """The real SDK and MCP loop, with Claude's side of the HTTP call scripted."""
    def handle(request):
        body = json.loads(request.content)
        seen.append(body)
        tools = {t["name"] for t in body.get("tools", [])}
        if tools and len(body["messages"]) == 1:
            name, args = ("search_rules", {"query": "arrows drawn value changed"}) if "search_rules" in tools else ("read_scorecard", {})
            content, reason = [{"type": "tool_use", "id": "toolu_1", "name": name, "input": args}], "tool_use"
        else:
            answer = ({"clause_ids": ["D-5", "D-99"]} if "search_rules" in tools
                      else {"evidence_ids": ["end-4"], "gaps": []} if tools else final)
            content, reason = [{"type": "text", "text": json.dumps(answer)}], "end_turn" if tools else stop
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "test", "content": content,
            "stop_reason": reason, "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 5}})
    return anthropic.AsyncAnthropic(api_key="test", http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handle)))


def run(final, monkeypatch, **kw):
    monkeypatch.setenv("DESK_MODEL", "test")
    seen = []
    return asyncio.run(agent.draft_ruling(CASES["01"], BOOK, fake_claude(seen, final, **kw))), seen


def test_agents_run_end_to_end(monkeypatch):
    result, seen = run(draft().model_dump(), monkeypatch)
    assert result["draft"]["outcome"] == "score_stands" and result["problems"] == []
    assert result["usage"] == {"input": 50, "output": 25, "calls": 5}
    toolsets = {frozenset(t["name"] for t in b["tools"]) for b in seen if b.get("tools")}
    assert toolsets == {frozenset({"search_rules", "read_clause"}), frozenset({"read_scorecard", "read_events"})}
    results = json.dumps([b["messages"][-1] for b in seen if len(b["messages"]) > 1])
    assert "Calculated total 49" in results and "D-5" in results
    lead = json.loads(seen[-1]["messages"][0]["content"])
    assert [c["id"] for c in lead["clauses"]] == ["D-5"]  # the invented D-99 is dropped


def fake_groq(seen, final, finish="stop"):
    def handle(request):
        body = json.loads(request.content)
        seen.append(body)
        tools = {t["function"]["name"] for t in body.get("tools", [])}
        message, reason = {"role": "assistant", "content": "done"}, finish
        if tools and len(body["messages"]) == 2:
            # The first call asks for the other agent's tool, which must be refused.
            asks = ([("read_scorecard", "{}"), ("search_rules", '{"query": "arrows drawn value changed"}')]
                    if "search_rules" in tools else [("read_scorecard", "{}")])
            message["tool_calls"] = [{"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": a}}
                                     for i, (n, a) in enumerate(asks)]
            reason = "tool_calls"
        elif not tools:
            name = body["response_format"]["json_schema"]["name"]
            message["content"] = json.dumps({"Clauses": {"clause_ids": ["D-5"]},
                                             "Evidence": {"evidence_ids": ["end-4"], "gaps": []}, "Draft": final}[name])
        return httpx.Response(200, json={
            "id": "1", "object": "chat.completion", "created": 1, "model": "test",
            "choices": [{"index": 0, "message": message, "finish_reason": reason}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})
    return groq.AsyncGroq(api_key="test", http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)))


def test_groq_runs_the_same_agents_and_checks(monkeypatch):
    monkeypatch.setenv("DESK_MODEL", "test")
    seen = []
    def go(final, **kw): return asyncio.run(agent.draft_ruling(CASES["01"], BOOK, fake_groq(seen, final, **kw)))
    result = go(draft().model_dump())
    assert result["draft"]["outcome"] == "score_stands" and result["origin"] == "groq"
    assert result["usage"]["calls"] == 7
    sent = json.dumps(seen)
    assert "There is no tool called read_scorecard" in sent and "Calculated total 49" in sent
    assert not any(b.get("tools") and b.get("response_format") for b in seen)
    assert go(draft(clause_quote="The archer may always change a score.").model_dump())["draft"]["outcome"] == "judge_decides"
    with pytest.raises(agent.DraftFailed):
        go(draft().model_dump(), finish="length")


def test_invented_quote_is_withheld(monkeypatch):
    result, _ = run(draft(clause_quote="The archer may always change a score.").model_dump(), monkeypatch)
    assert result["draft"]["outcome"] == "judge_decides" and result["problems"]


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_early_stop_gives_no_draft(monkeypatch, stop):
    with pytest.raises(agent.DraftFailed):
        run(draft().model_dump(), monkeypatch, stop=stop)


def test_judge_screen(monkeypatch, tmp_path):
    monkeypatch.setenv("DESK_DB", str(tmp_path / "t.db"))
    monkeypatch.delenv("DESK_MODEL", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    from desk.web import app
    c = TestClient(app, base_url="http://localhost")
    assert "expected" not in c.get("/api/cases/01").json()
    r = c.post("/api/cases/01/draft", json={})
    assert r.status_code == 502 and "DESK_MODEL" in r.json()["error"]
    def decide(**b): return c.post("/api/cases/01/decision", json=b).status_code
    assert decide(action="accept", judge="A") == 400  # nothing to accept yet
    assert decide(action="change", judge="", ruling="x") == 400
    assert decide(action="change", judge="A", ruling="") == 400
    log.add("01", "draft", {"draft": draft().model_dump()})
    assert decide(action="accept", judge="A") == 201
    assert log.entries("01")[-1]["body"] == {"action": "accept", "judge": "A", "ruling": "Stands."}
    assert c.post("/api/cases/01/decision", content="{}", headers={"content-type": "text/plain"}).status_code == 415
    assert TestClient(app, base_url="http://evil.example").get("/api/cases").status_code == 400
    for sql in ("DELETE FROM log", "UPDATE log SET body='x'"):
        with pytest.raises(sqlite3.DatabaseError), log.connect() as db:
            db.execute(sql)
