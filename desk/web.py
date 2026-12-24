"""The judge's screen: python -m desk.web"""
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from . import agent, cases, log, rules

BOOK = rules.load()
CASES = cases.load(BOOK)


def error(message, status):
    return JSONResponse({"error": message}, status)


async def index(request):
    return FileResponse(Path(__file__).parent / "index.html")


async def list_cases(request):
    return JSONResponse({
        "rulebook": {"title": BOOK["title"], "demo": BOOK["demo"]},
        "cases": [{"id": c["id"], "title": c["title"]} for c in CASES.values()],
    })


async def get_case(request):
    case = CASES.get(request.path_params["id"])
    if not case:
        return error("No such case.", 404)
    return JSONResponse({
        "id": case["id"], "title": case["title"], "dispute": case["dispute"],
        "facts": cases.facts(case), "log": await run_in_threadpool(log.entries, case["id"]),
    })


async def body_of(request):
    # Requiring JSON makes browsers block form posts from other sites.
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        return None
    try:
        body = await request.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


async def post_draft(request):
    case = CASES.get(request.path_params["id"])
    if not case:
        return error("No such case.", 404)
    if await body_of(request) is None:
        return error("Send JSON.", 415)
    try:
        result = await agent.draft_ruling(case, BOOK)
    except agent.DraftFailed as e:
        return error(f"No draft. {e} You can still decide from the evidence.", 502)
    await run_in_threadpool(log.add, case["id"], "draft", result)
    return JSONResponse(result)


async def post_decision(request):
    case = CASES.get(request.path_params["id"])
    if not case:
        return error("No such case.", 404)
    body = await body_of(request)
    if body is None:
        return error("Send JSON.", 415)
    fields = {k: str(body.get(k) or "").strip()[:1000] for k in ("action", "judge", "ruling")}
    if fields["action"] not in ("accept", "change", "jury"):
        return error("Choose accept, change or jury.", 400)
    if not fields["judge"]:
        return error("Enter the judge's name.", 400)
    drafts = [e for e in await run_in_threadpool(log.entries, case["id"]) if e["type"] == "draft"]
    if fields["action"] == "accept":
        if not drafts or drafts[-1]["body"]["draft"]["outcome"] == "judge_decides":
            return error("There is no draft ruling to accept. Write your own ruling.", 400)
        fields["ruling"] = drafts[-1]["body"]["draft"]["ruling"]
    elif not fields["ruling"]:
        return error("Write your ruling or the reason for sending it to the jury.", 400)
    await run_in_threadpool(log.add, case["id"], "decision", fields)
    return JSONResponse(fields, 201)


# ponytail: the judge types their name and the server only answers on this machine.
# Add real sign-in before hosting it anywhere else.
app = Starlette(
    routes=[
        Route("/", index),
        Route("/api/cases", list_cases),
        Route("/api/cases/{id}", get_case),
        Route("/api/cases/{id}/draft", post_draft, methods=["POST"]),
        Route("/api/cases/{id}/decision", post_decision, methods=["POST"]),
    ],
    middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])],
)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
