"""Runs the same agents on a Groq model. Groq has no Claude models, so results here measure another model."""
import json
import os

import groq

from .check import DraftFailed

MAX_TOKENS = 3000  # the free plan allows 8,000 tokens a minute, input included


def make_client():
    # ponytail: the free plan's limits are met by waiting on Groq's retry-after, so runs are slow, not failed.
    return groq.AsyncGroq(api_key=os.environ["GROQ_API_KEY"], max_retries=10)


async def _send(client, usage, **kw):
    try:
        reply = await client.chat.completions.create(max_completion_tokens=MAX_TOKENS, **kw)
    except groq.APIConnectionError as e:
        raise DraftFailed("Could not reach Groq.") from e
    except groq.APIStatusError as e:
        raise DraftFailed(f"Groq returned an error ({e.status_code}): {e.message}") from e
    usage["input"] += reply.usage.prompt_tokens
    usage["output"] += reply.usage.completion_tokens
    usage["calls"] += 1
    return reply.choices[0]


async def _call(mcp, allowed, call):
    if call.function.name not in allowed:
        return f"There is no tool called {call.function.name}."
    try:
        result = await mcp.call_tool(call.function.name, json.loads(call.function.arguments or "{}"))
    except Exception as e:  # bad arguments go back to the model so it can correct them
        return f"That call failed: {e}"
    return "\n".join(c.text for c in result.content if c.type == "text") or "Nothing found."


async def read(client, model, mcp, tools, allowed, system, dispute, schema, usage):
    specs = [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
             for t in tools if t.name in allowed]
    messages = [{"role": "system", "content": system}, {"role": "user", "content": f"<dispute>{dispute}</dispute>"}]
    seen, notes = {}, ""  # a dict drops lines that several searches returned
    for _ in range(8):
        choice = await _send(client, usage, model=model, messages=messages, tools=specs)
        calls = choice.message.tool_calls or []
        if not calls:
            notes = choice.message.content or ""
            break
        messages.append({"role": "assistant", "content": choice.message.content,
                         "tool_calls": [c.model_dump(include={"id", "type", "function"}) for c in calls]})
        for c in calls:
            text = await _call(mcp, allowed, c)
            seen.update(dict.fromkeys(text.splitlines()))
            messages.append({"role": "tool", "tool_call_id": c.id, "content": text})
    # Groq cannot combine tools with a guaranteed output format, so the answer is a separate request.
    found = {"dispute": json.loads(dispute), "tool_results": list(seen), "your_notes": notes}
    return await answer(client, model, system, json.dumps(found), schema, usage)


async def answer(client, model, system, content, schema, usage):
    choice = await _send(
        client, usage, model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": content}],
        response_format={"type": "json_schema", "json_schema": {
            "name": schema.__name__, "strict": True,
            "schema": {**schema.model_json_schema(), "additionalProperties": False}}},
    )
    if choice.finish_reason != "stop":
        raise DraftFailed(f"The model stopped early: {choice.finish_reason}")
    return schema.model_validate_json(choice.message.content or "")
