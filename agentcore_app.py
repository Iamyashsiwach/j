"""Amazon Bedrock AgentCore Runtime entrypoint. Payload: {"case_id": "01"}"""
from bedrock_agentcore.runtime import BedrockAgentCoreApp

from desk import agent, cases, rules

app = BedrockAgentCoreApp()
BOOK = rules.load()
CASES = cases.load(BOOK)


@app.entrypoint
async def invoke(payload):
    case = CASES.get(str(payload.get("case_id")))
    if not case:
        return {"error": "Unknown case_id."}
    try:
        return await agent.draft_ruling(case, BOOK)
    except agent.DraftFailed as e:
        return {"error": str(e)}


if __name__ == "__main__":
    app.run()
