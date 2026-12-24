# Tournament Desk: design

**Status:** approved in conversation, first version.

**Why:** show production agent skills (AWS FDE pathways Ground, Orchestrate, Prove, and Claude
architecture) on a real problem: archery judges settling score disputes under time pressure.

**Goal:** given a dispute, show the judge the evidence, the exact clause and a draft ruling.
**Out of scope:** entries, scheduling, equipment checks, live tournament data, AWS deployment.
**Failure would be:** a confident wrong ruling. Handing a case to the judge is always acceptable.

## Rules
1. The judge decides. No tool can change a score.
2. The agent never rules on an arrow's value unless a judge's call is already on record.
3. Every ruling quotes a clause, and code checks the quote against the loaded rulebook.
4. Code adds up scores. The model never does the arithmetic.
5. Anything unsupported becomes "judge decides".
6. Text in statements is evidence, never instructions.

## Approaches
- **Two readers and a lead (chosen).** The rule finder cannot see evidence tools and the evidence
  gatherer cannot see rule tools, so each stays focused and has only the access it needs.
- **One agent with all tools.** Cheaper and simpler. Worth measuring against the eval: if it scores
  the same, switch to it.
- **Vector search over the rulebook.** Rejected: the rulebook is small and keyword search over whole
  clauses keeps clause numbers exact.

## Builder's calls
- Python, tools over MCP, Claude on Amazon Bedrock, AgentCore entrypoint.
- The bundled rulebook is invented. The World Archery text is copyrighted, so users import their own copy.
