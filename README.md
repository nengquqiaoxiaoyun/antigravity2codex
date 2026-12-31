# antigravity2codex

**English** · [简体中文](README.zh-CN.md)

**Antigravity decides. Codex executes.** A zero-dependency plugin that lets [Google Antigravity](https://antigravity.google) plan, delegate and review coding work, while the local [Codex CLI](https://developers.openai.com/codex/cli/) does the hands-on execution in an isolated Git worktree. No copy-pasting between agents.

```text
You:          "Plan this change, have Codex implement it, review it, then tell me."
Antigravity:  understands intent → writes a tight task spec → calls codex_run
Codex:        edits code in a throwaway worktree → runs checks → returns structured JSON
Antigravity:  reads the real diff → re-runs checks → sends fixes back (max 2 rounds)
You:          "Looks good, merge it."
```

---

## Contents

- [Why](#why)
- [How it works](#how-it-works)
- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Usage](#usage)
- [MCP tools reference](#mcp-tools-reference)
- [Standalone CLI](#standalone-cli)
- [Run records and result schema](#run-records-and-result-schema)
- [Safety model](#safety-model)
- [Configuration](#configuration)
- [Use with other MCP clients](#use-with-other-mcp-clients)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)
- [Uninstall](#uninstall)
- [License](#license)

## Why

Different models are good at different things. A strong planner understands vague intent, breaks work down and keeps the big picture, but may gloss over small details. A strong executor follows precise instructions carefully, but needs a clear spec. Pairing them works well, except the usual way of pairing them is you copying plans and outputs back and forth.

antigravity2codex removes that step:

- **Antigravity** keeps the roles of planner, dispatcher and reviewer.
- **Codex** gets a precise task spec and a safe sandbox to work in.
- **You** only set the goal and approve side effects such as merging or pushing.

The reviewer never takes the executor's word for it. Every round produces a real Git patch and recorded check exit codes that Antigravity inspects before reporting back.

## How it works

```mermaid
flowchart LR
    U["You: goal and approvals"] --> A["Antigravity: plan and task spec"]
    A -->|codex_run| W["Isolated Git worktree on branch a2c/run_id"]
    W --> C["Codex CLI: edit, run checks, return JSON"]
    C -->|codex_diff| R["Antigravity: review real patch"]
    R -->|issues found, rounds left| F["codex_fix: same session, same worktree"]
    F --> C
    R -->|clean or needs decision| U
    U -->|explicit approval| M["Merge / push / install"]
```

1. **Baseline.** The agent checks the target repository's branch, `HEAD` and uncommitted changes.
2. **Task spec.** It writes a spec with the goal, allowed and forbidden files, positive and negative cases, checks to run and stop conditions.
3. **Execute.** `codex_run` creates a new worktree from `HEAD` on branch `a2c/<run_id>` and runs `codex exec` non-interactively with the `workspace-write` sandbox. Codex must answer in a fixed JSON schema.
4. **Review.** `codex_diff` returns the full patch against the base commit, including new files. The agent reviews it and re-runs checks where it can.
5. **Fix.** If real problems remain, `codex_fix` resumes the same Codex session in the same worktree. The default limit is 2 rounds in total.
6. **Report.** You get the summary, evidence, open risks and the branch to merge. Nothing is merged, pushed or deleted without your approval.

## Features

- **Visible in Codex Desktop automatically.** Runs use Codex `app-server` by default so each task appears in your Codex Desktop thread list without copying thread IDs. Pass `--headless` (or `A2C_ENGINE=cli`) for silent `codex exec` runs.
- **Installs like a plugin.** One command adds an MCP server with 7 tools and a workflow skill to Antigravity.
- **Never touches your working tree.** Every write task runs in its own `git worktree`.
- **Structured results.** Codex answers through `--output-schema` with `status`, `summary`, `changed_files`, `checks`, `risks` and `questions`.
- **Complete patches.** New files are included, and the patch is always taken against the original base commit.
- **Bounded retries.** Follow-up fixes reuse the Codex `thread_id` and stop at a configurable limit (1–3, default 2).
- **Zero dependencies.** Three Python files using only the standard library (Python 3.7+).
- **Usable on its own.** `a2c.py` is a plain CLI, and `mcp_server.py` works with any stdio MCP client.

## Requirements

| Requirement | Notes |
| --- | --- |
| Python 3.7+ | Standard library only |
| Git | `git worktree` support (any recent Git) |
| Codex CLI | Installed and signed in. Check with `codex login status`. Tested with `codex-cli 0.167.0-alpha.3.2` |
| Google Antigravity | For plugin mode. The CLI and MCP server also work without it |

On Windows, if `codex` is not on `PATH`, the tool also looks for the CLI bundled with the Codex desktop app at `~/.codex/plugins/.plugin-appserver/codex.exe`.

## Installation

```bash
git clone https://github.com/nengquqiaoxiaoyun/antigravity2codex.git
cd antigravity2codex
python install.py
```

The installer copies the plugin to `~/.gemini/config/plugins/antigravity2codex/` and writes an `mcp_config.json` with absolute paths to your current Python interpreter and the MCP server.

Then check the environment and reload Antigravity:

```bash
python ~/.gemini/config/plugins/antigravity2codex/a2c.py doctor
```

```json
{
  "git": "C:\\Program Files\\Git\\cmd\\git.exe",
  "codex_version": "codex-cli 0.167.0-alpha.3.2",
  "codex_login": "Logged in using ChatGPT",
  "ok": true
}
```

Restart Antigravity, or refresh its UI, and confirm that **antigravity2codex** is enabled under **Customizations → Plugins**.

Installer options:

```bash
python install.py --target /custom/plugin/dir   # install somewhere else
python install.py --python /path/to/python3     # pin the interpreter the MCP server uses
python install.py --uninstall                   # remove the installed plugin
```

## Usage

Talk to Antigravity normally. The bundled skill teaches it when and how to use the tools.

**Check the setup**

> Check whether Codex is ready to take tasks.

**Read-only analysis**

> Have Codex review the storage layer in `C:\work\my-app` read-only and list the top three risks.

**Implement a change**

> Plan how to add input validation to the signup form in `~/work/my-app`. Let Codex implement it in a worktree, review the diff, and report back.

**Follow up**

> Show me the diff of the last run.
>
> Looks good. Merge branch `a2c/<run_id>` into `main`.
>
> Discard that run and clean up the worktree.

### Tips for good results

- **Commit first.** Worktrees start from `HEAD`, so uncommitted changes in your main working tree are not visible to Codex.
- **Name the checks.** Mention the existing test or build commands so Codex runs them and reports real exit codes.
- **Limit the scope.** Saying which files may change makes review faster and keeps Codex from wandering.

## MCP tools reference

| Tool | Parameters | Description |
| --- | --- | --- |
| `codex_doctor` | — | Reports the Python, Git and Codex CLI versions and the Codex login state |
| `codex_ask` | `repo`, `task`, `title?`, `model?`, `timeout?`, `headless?` | Read-only Codex check (visible in Codex Desktop by default). Nothing is written |
| `codex_run` | `repo`, `task`, `title?`, `max_rounds?`, `model?`, `timeout?`, `headless?` | Creates the worktree and branch `a2c/<run_id>`, runs Codex, returns the result and a diff summary |
| `codex_fix` | `run_id`, `task`, `model?`, `timeout?` | Resumes the same session in the same worktree for another round |
| `codex_status` | `run_id?` | Metadata and last result for one run, or the recent runs |
| `codex_diff` | `run_id` | Changed files and the full patch against the base commit |
| `codex_clean` | `run_id`, `discard?` | Removes the worktree and keeps the branch. Refuses dirty worktrees unless `discard` is `true` |

- `repo` is the absolute path of a Git repository root that has at least one commit.
- `task` is the instruction text or a path to a UTF-8 file. Long texts are passed through a temporary file automatically.
- `timeout` is in seconds (30–1800, default 600). `max_rounds` is 1–3 (default 2).

## Standalone CLI

Every MCP tool maps to an `a2c.py` subcommand.

```bash
python a2c.py doctor
python a2c.py ask  /path/to/repo "List the public functions in src/ and flag any without docstrings"
python a2c.py run  /path/to/repo ./task.md --max-rounds 2
python a2c.py status            # recent runs
python a2c.py status <run_id>   # one run
python a2c.py diff   <run_id>
python a2c.py fix    <run_id> "Reject empty input and re-run the existing tests"
python a2c.py clean  <run_id> [--discard]
python a2c.py list --limit 20
```

Global options: `--out-dir <dir>` for the run records location and `--codex <path>` for the Codex executable.

## Run records and result schema

Each run is stored outside your repository:

```text
~/.a2c/runs/<run_id>/
├── meta.json             # repo, base commit, branch, worktree, thread_id, rounds
├── task-r1.md            # task spec of each round
├── result-r1.json        # structured answer from Codex
├── changes-r1.patch      # full patch against the base commit (write runs)
├── events-r1.jsonl       # raw Codex event stream
├── result.schema.json    # schema Codex must follow
└── worktree/             # isolated checkout (removed by clean)
```

Codex's final answer must match this shape:

```json
{
  "status": "done | blocked | needs_input",
  "summary": "What was done",
  "changed_files": ["calc.py", "test_calc.py"],
  "checks": [{ "command": "python test_calc.py", "exit_code": 0, "note": "all passed" }],
  "risks": [],
  "questions": []
}
```

## Safety model

| Guard | Behavior |
| --- | --- |
| Sandbox | Only Codex `read-only` (ask) and `workspace-write` (run). `danger-full-access` is never used |
| Isolation | Write tasks run in a separate worktree. Your main working tree and branch stay untouched |
| Approvals | Codex runs with `-a never`, so it cannot pause to ask for broader permissions |
| Prompt guard | Every task is prefixed with rules that forbid `git push`, edits outside the worktree, installs and deleting external paths |
| Round limit | Follow-up fixes stop at `max_rounds` to prevent endless loops and wasted quota |
| Cleanup | Dirty worktrees are never removed without an explicit `discard` |
| No auto-publish | Nothing is merged, pushed or installed by the tool |
| Log hygiene | Raw Codex stderr is reduced to a short error category before it is stored |

Codex still uses your Codex account and quota. Review patches before merging, as you would with any contributor.

## Configuration

| Setting | Default | Purpose |
| --- | --- | --- |
| `CODEX_BIN` env / `--codex` | `PATH`, then the Codex desktop bundle on Windows | Codex executable |
| `A2C_HOME` env / `--out-dir` | `~/.a2c` (runs in `~/.a2c/runs`) | Where run records and temporary task files go |
| `A2C_ENGINE` env / `--headless` | `desktop` (`app-server`, visible in Codex Desktop) | Set `cli` or pass `--headless` for silent `codex exec` runs |
| `--model` / `model` | Codex default | Codex model override |
| `--max-rounds` / `max_rounds` | `2` | Total rounds including fixes (1–3) |
| `--timeout` / `timeout` | `600` | Seconds per Codex invocation |

## Use with other MCP clients

`mcp_server.py` is a plain stdio MCP server, so other clients can use it too. Point the client at your Python interpreter and the script:

```json
{
  "mcpServers": {
    "antigravity2codex": {
      "command": "/usr/bin/python3",
      "args": ["-I", "/absolute/path/to/antigravity2codex/mcp_server.py"]
    }
  }
}
```

Only Antigravity has been tested so far.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `codex CLI not found` | Install the Codex CLI, or set `CODEX_BIN` to its full path |
| `check codex login status` | Run `codex login` |
| `quota or rate limit` | Wait for the Codex quota to reset, then retry |
| `unsupported Codex CLI flags` | Update the Codex CLI. The tool relies on `exec --output-schema`, `--json`, `-o` and `exec resume` |
| `repository has no commits yet` | Make an initial commit first |
| `max rounds reached` | Review manually, or start a new `codex_run` with a revised spec |
| Plugin not visible in Antigravity | Restart Antigravity or refresh its UI. Check that `mcp_config.json` exists in the plugin folder |
| Tool call times out in the client | Split the task into smaller ones, or raise `timeout` if your client allows longer calls |

## Limitations

- Worktrees start from the last commit. Uncommitted changes are not included.
- Every `run` leaves an `a2c/<run_id>` branch. Delete old branches with `git branch -D` when you no longer need them.
- Each MCP tool call blocks until Codex finishes. Very long tasks can exceed the client's tool timeout.
- Tested on Windows 11 with Python 3.7 and Git 2.47. macOS and Linux should work but have not been verified yet.
- The Codex CLI is evolving quickly, and flag changes in future versions may need small updates here.

## Uninstall

```bash
python install.py --uninstall
```

Run records in `~/.a2c` are kept. Delete that folder manually if you want them gone.

## License

[MIT](LICENSE)
