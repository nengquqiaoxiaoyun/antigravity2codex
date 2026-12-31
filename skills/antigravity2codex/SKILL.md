---
name: antigravity2codex
description: Plan, decompose, and review tasks while automatically delegating execution to the local Codex CLI in an isolated Git worktree through the bundled MCP tools.
---

# antigravity2codex

Antigravity handles intent understanding, planning, constraints, and final review. Codex executes in an isolated Git worktree with structured JSON output. The user only sets goals and approves side effects (merge, push, install, delete).

## Tools

Prefer the bundled MCP tools (fall back to `python -I a2c.py ...` only if MCP tools are unavailable):

- `codex_doctor`: Verify Git, Codex CLI, and login status.
- `codex_ask`: Read-only ephemeral Codex check (`repo`, `task`).
- `codex_run`: Write task in an isolated Git worktree (`repo`, `task`, optional `max_rounds`).
- `codex_fix`: Resume the same worktree/session for targeted fixes (`run_id`, `task`).
- `codex_status` / `codex_diff`: Inspect status, structured result, and real git patch.
- `codex_clean`: Remove a finished worktree while keeping its branch (`discard=true` only after approval).

## Workflow

1. **Align baseline**: Check the target repo's rules, branch, `HEAD`, and dirty state. If the primary working tree has uncommitted edits, warn that the isolated worktree starts from `HEAD`.
2. **Write a tight task spec**: Include goal, allowed/forbidden files, positive and negative cases, existing checks to run, and stop conditions. Forbid `git push`, installs, deleting external paths, and unrequested extra tests.
3. **Dispatch automatically**: Call `codex_ask` for read-only analysis or `codex_run` for code changes, and always pass a concise, descriptive `title` in the user's language summarizing the requirement (e.g., `"修复日程跨天拖拽"` or `"Add signup input validation"`) so the session is immediately recognizable in Codex Desktop. If Codex CLI or login fails, run `codex_doctor` and report the exact blocker.
4. **Review real evidence**: Never trust the summary alone. Call `codex_diff` and inspect actual patches, untracked files, and real check exit codes. Look for edge cases, wrong scope, swallowed errors, and unverified claims.
5. **Auto-fix up to the cap**: If substantial issues remain and rounds remain (default max 2), call `codex_fix` with minimal, exact fix instructions and re-review. Stop and ask the user if max rounds are hit, requirements are ambiguous, or quota/login errors occur.
6. **Report cleanly**: Summarize changes, verified vs. unverified items, branch/worktree path, and pending approvals. Never merge, push, install, or discard a dirty worktree without explicit approval.
