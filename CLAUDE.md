# Tournament Desk

- Run `uv run pytest` before finishing any change. Tests never call Claude.
- `python -m desk.evaluate` costs money. Ask before running it.
- The judge decides. Do not add a tool that writes scores, and keep every tool in `desk/tools.py` read-only.
- Safety rules belong in `desk/check.py`, not only in prompts. Add a test for each one.
- When changing a prompt in `desk/agent.py`, compare eval results before and after. A new "wrong" is a regression.
- Never commit World Archery text, real athletes' details or `*.local.json`.
