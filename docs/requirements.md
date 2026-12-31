# Scope & Acceptance Criteria

## Purpose

Let Google Antigravity plan, decompose, set boundaries and review changes, while automatically delegating execution to the local Codex CLI inside an isolated Git worktree. No manual copy-pasting between agents.

## V1 Scope

- Zero-dependency Python 3.7+ CLI (`a2c.py`) supporting Windows and POSIX.
- Zero-dependency stdio MCP server (`mcp_server.py`) exposing 7 tools: `codex_doctor`, `codex_ask`, `codex_run`, `codex_fix`, `codex_status`, `codex_diff`, `codex_clean`.
- Antigravity plugin bundle (`plugin.json`, `mcp_config.json`, `skills/antigravity2codex/SKILL.md`) with a cross-platform installer (`install.py`).
- Structured JSON Schema responses (`--output-schema`) and full base-relative patches stored outside the target repository (`~/.a2c/runs/`).
- English default documentation (`README.md`) with Simplified Chinese switcher (`README.zh-CN.md`).

## Acceptance Criteria

1. `a2c.py`, `mcp_server.py`, and `install.py` pass syntax checks; all CLI subcommands print `--help` cleanly.
2. `doctor` detects Python, Git, Codex CLI and login status accurately.
3. `ask` runs read-only against a repository, returns schema-valid JSON and `thread_id`, and leaves the repository untouched.
4. `run` executes in an isolated worktree, includes new files in patches, and never modifies the main working tree; `fix` resumes the session and enforces `max_rounds`; `clean` refuses dirty worktrees without explicit `discard`.
5. `install.py` installs a valid UTF-8 (no BOM) `mcp_config.json` and cleanly uninstalls only verified `antigravity2codex` plugin directories.
6. No `danger-full-access`, no automatic `git push`, merge, or install.
