# Feature map

Stable IDs for the user-facing paths. Each row lists how to trigger the feature, what success looks like, and the guard that must hold.

| ID | User goal | Entry point | Success signal | Guard (negative case) |
| --- | --- | --- | --- | --- |
| A01 | Check the environment | `codex_doctor` / `a2c.py doctor` | `ok: true` with Git, Codex version and login state | Missing tool or login exits non-zero with a clear message |
| A02 | Read-only analysis | `codex_ask` / `a2c.py ask` | Exit 0, schema-valid JSON, `thread_id`; repository unchanged | Empty task, non-Git directory or repository without commits is rejected |
| A03 | Code change in isolation | `codex_run` / `a2c.py run` | New `a2c/<run_id>` branch and worktree; patch includes new files | Main working tree is never modified; only `workspace-write` sandbox |
| A04 | Review-driven fix | `codex_fix` / `a2c.py fix` | Same session resumes in the same worktree; new round patch | Rejected after `max_rounds` or for read-only runs |
| A05 | Run history | `codex_status` / `a2c.py list`, `status` | Recent runs or full metadata for one run | Invalid run IDs rejected by pattern |
| A06 | Inspect real changes | `codex_diff` / `a2c.py diff` | Changed-file list plus full patch against the base commit | Read-only runs report no changes |
| A07 | Clean up | `codex_clean` / `a2c.py clean` | Worktree removed, branch kept | Dirty worktree refused unless `discard` is set |
| A08 | Plugin install | `python install.py` | Plugin directory with absolute-path `mcp_config.json`; 7 MCP tools listed | Uninstall refuses directories that are not this plugin |

## Verification log

| Date | Environment | Scope | Result |
| --- | --- | --- | --- |
| 2026-12-31 | Windows 11, Python 3.7.7, Git 2.47.1, codex-cli 0.167.0-alpha.3.2 | A01–A08 via CLI, MCP and Desktop-visible `app-server` | Pass |
| — | macOS / Linux | All | Not yet verified |
