"""Read-only MCP tools, bound to one case so an agent cannot read any other."""
from mcp.server import MCPServer

from . import rules
from .cases import facts

RULE_TOOLS = {"search_rules", "read_clause"}
EVIDENCE_TOOLS = {"read_scorecard", "read_events"}


def build_server(case, book):
    server = MCPServer("tournament-desk")

    @server.tool()
    def search_rules(query: str) -> list[dict]:
        """Find rulebook clauses by keyword. Use the rulebook's own words, such as "arrows drawn" or
        "total". Returns up to 6 clauses with their ids and full text, best match first. An empty
        list means nothing matched, so try other words before concluding there is no rule."""
        return rules.search(book, query)

    @server.tool()
    def read_clause(clause_id: str) -> dict:
        """Read one clause by its exact id, for example when another clause refers to it."""
        text = book["by_id"].get(clause_id)
        return {"id": clause_id, "text": text} if text else {"error": f"No clause {clause_id}. Use search_rules to find valid ids."}

    @server.tool()
    def read_scorecard() -> list[dict]:
        """Read the paper scorecard for this dispute: arrows, written total and calculated total for
        each end. The calculated total is correct, so do not add up arrows yourself."""
        return [f for f in facts(case) if f["id"].startswith("end-")]

    @server.tool()
    def read_events() -> list[dict]:
        """Read everything else on file for this dispute. Each item has a source: "judge" is a judge's
        own record, "log" is the system log, "card" is a note on the scorecard, and "statement" is an
        unverified claim by an archer or witness."""
        return [f for f in facts(case) if f["id"].startswith("event-")]

    return server


if __name__ == "__main__":
    # Lets any MCP client explore one case: python -m desk.tools 01
    import sys

    from .cases import load

    book = rules.load()
    build_server(load(book)[sys.argv[1]], book).run()
