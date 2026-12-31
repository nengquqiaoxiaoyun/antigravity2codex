# Agent guidelines

- Read `README.md` and `docs/feature-map.md` before changing behavior. List the affected feature IDs.
- Keep `a2c.py`, `mcp_server.py` and `install.py` dependency-free (Python 3.7+ standard library only).
- The MCP server must write nothing but JSON-RPC messages to stdout. Run all work in subprocesses.
- Never weaken the safety model: no `danger-full-access`, no automatic push, merge or install, no deletion of dirty worktrees without explicit `discard`.
- When behavior changes, update the feature map and both READMEs (`README.md`, `README.zh-CN.md`). Record what was verified, what failed and what remains unverified.
- Do not commit credentials, personal paths or run records.
