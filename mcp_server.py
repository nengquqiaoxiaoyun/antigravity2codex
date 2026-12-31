"""Zero-dependency stdio MCP server wrapping a2c.py for Antigravity."""
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

HERE = Path(__file__).resolve().parent
A2C = HERE / "a2c.py"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
TASK_DIR = Path(os.environ.get("A2C_HOME", str(Path.home() / ".a2c"))) / "tasks"


def task_arg(task):
    # 长任务单落盘后传路径，避开 Windows 命令行长度上限与引号转义问题
    try:
        if len(task) < 260 and Path(task).is_file():
            return task
    except (OSError, ValueError):
        pass
    TASK_DIR.mkdir(parents=True, exist_ok=True)
    path = TASK_DIR / (uuid.uuid4().hex + ".md")
    path.write_text(task + "\n", encoding="utf8")
    return str(path)

TOOLS = [
    {
        "name": "codex_doctor",
        "description": "Check whether Python, Git, Codex CLI, and Codex login are ready.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "codex_ask",
        "description": "Run a read-only Codex check against a Git repository (visible in Codex Desktop by default) and return structured JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "Absolute path to the target Git repository root."},
                "task": {"type": "string", "description": "Clear instruction text or path to a UTF-8 task file."},
                "title": {"type": "string", "description": "Short descriptive title shown in Codex Desktop in the user's language (auto-derived from task if omitted)."},
                "model": {"type": "string", "description": "Optional Codex model override."},
                "timeout": {"type": "integer", "minimum": 30, "maximum": 1800},
                "headless": {"type": "boolean", "description": "Set true to use silent codex exec instead of a Desktop-visible thread."},
            },
            "required": ["repo", "task"],
            "additionalProperties": False,
        },
    },
    {
        "name": "codex_run",
        "description": "Run Codex in a new isolated Git worktree and branch (visible in Codex Desktop by default; never modifies the main working tree). Returns run_id, branch, worktree, diff summary, and structured JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string", "description": "Absolute path to the target Git repository root."},
                "task": {"type": "string", "description": "Task spec with goal, allowed/forbidden files, positive/negative cases, and checks to run."},
                "title": {"type": "string", "description": "Short descriptive title shown in Codex Desktop in the user's language (auto-derived from task if omitted)."},
                "max_rounds": {"type": "integer", "enum": [1, 2, 3], "description": "Max execution rounds including follow-up fixes (default 2)."},
                "model": {"type": "string", "description": "Optional Codex model override."},
                "timeout": {"type": "integer", "minimum": 30, "maximum": 1800},
                "headless": {"type": "boolean", "description": "Set true to use silent codex exec instead of a Desktop-visible thread."},
            },
            "required": ["repo", "task"],
            "additionalProperties": False,
        },
    },
    {
        "name": "codex_fix",
        "description": "Resume an existing write-mode Codex run in its same isolated worktree for a review-driven fix round (enforces max_rounds).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string", "description": "run_id returned by codex_run."},
                "task": {"type": "string", "description": "Specific defects and minimal fix instructions."},
                "model": {"type": "string", "description": "Optional Codex model override."},
                "timeout": {"type": "integer", "minimum": 30, "maximum": 1800},
            },
            "required": ["run_id", "task"],
            "additionalProperties": False,
        },
    },
    {
        "name": "codex_status",
        "description": "Show status and last structured result for one run_id, or list recent runs if omitted.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "codex_diff",
        "description": "Return the actual git patch and untracked files produced by a write-mode Codex run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string"},
            },
            "required": ["run_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "codex_clean",
        "description": "Remove a finished run's worktree directory while preserving its branch. Refuses dirty worktrees unless discard is true.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_id": {"type": "string"},
                "discard": {"type": "boolean", "description": "Set true only after explicit user approval to discard uncommitted edits."},
            },
            "required": ["run_id"],
            "additionalProperties": False,
        },
    },
]


def run_a2c(cli_args, timeout=660):
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    # 子进程运行 a2c.py，避免任何输出污染 MCP stdio JSON-RPC 管道
    result = subprocess.run(
        [sys.executable, "-I", str(A2C)] + cli_args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        env=env,
        creationflags=FLAGS,
    )
    stdout = result.stdout.decode("utf8", errors="replace").strip()
    stderr = result.stderr.decode("utf8", errors="replace").strip()
    text = stdout if stdout else stderr
    if not text:
        text = "exit_code=%d" % result.returncode
    if result.returncode and stdout and stderr:
        text = stdout + "\n\nstderr: " + stderr
    return text, result.returncode != 0


def call_tool(name, arguments):
    args = arguments if isinstance(arguments, dict) else {}
    timeout = int(args.get("timeout", 600))
    if name == "codex_doctor":
        return run_a2c(["doctor"], timeout=30)
    if name in ("codex_ask", "codex_run"):
        repo = str(args.get("repo", "")).strip()
        task = str(args.get("task", "")).strip()
        if not repo or not task:
            return "Missing required parameters: repo and task", True
        cmd = ["ask" if name == "codex_ask" else "run", repo, task_arg(task), "--timeout", str(timeout)]
        if name == "codex_run" and args.get("max_rounds") is not None:
            cmd.extend(["--max-rounds", str(int(args["max_rounds"]))])
        if args.get("title"):
            cmd.extend(["--title", str(args["title"]).strip()])
        if args.get("model"):
            cmd.extend(["--model", str(args["model"])])
        if args.get("headless") is True:
            cmd.append("--headless")
        return run_a2c(cmd, timeout=timeout + 60)
    if name == "codex_fix":
        run_id = str(args.get("run_id", "")).strip()
        task = str(args.get("task", "")).strip()
        if not run_id or not task:
            return "Missing required parameters: run_id and task", True
        cmd = ["fix", run_id, task_arg(task), "--timeout", str(timeout)]
        if args.get("title"):
            cmd.extend(["--title", str(args["title"]).strip()])
        if args.get("model"):
            cmd.extend(["--model", str(args["model"])])
        if args.get("headless") is True:
            cmd.append("--headless")
        return run_a2c(cmd, timeout=timeout + 60)
    if name == "codex_status":
        cmd = ["status"]
        if args.get("run_id"):
            cmd.append(str(args["run_id"]).strip())
        return run_a2c(cmd, timeout=30)
    if name == "codex_diff":
        run_id = str(args.get("run_id", "")).strip()
        if not run_id:
            return "Missing required parameter: run_id", True
        return run_a2c(["diff", run_id], timeout=30)
    if name == "codex_clean":
        run_id = str(args.get("run_id", "")).strip()
        if not run_id:
            return "Missing required parameter: run_id", True
        cmd = ["clean", run_id]
        if args.get("discard") is True:
            cmd.append("--discard")
        return run_a2c(cmd, timeout=30)
    return "Unknown tool: " + str(name), True


def send(payload):
    data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf8")
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def handle(msg):
    msg_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}
    if method == "notifications/initialized" or msg_id is None:
        return
    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested in SUPPORTED_PROTOCOLS else "2024-11-05"
        send({
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "antigravity2codex", "version": "0.2.1"},
            },
        })
        return
    if method == "ping":
        send({"jsonrpc": "2.0", "id": msg_id, "result": {}})
        return
    if method == "tools/list":
        send({"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}})
        return
    if method == "tools/call":
        name = params.get("name")
        try:
            text, is_error = call_tool(name, params.get("arguments"))
        except (OSError, ValueError, TypeError, subprocess.SubprocessError) as err:
            text, is_error = "Execution error: " + type(err).__name__ + ": " + str(err), True
        send({
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "content": [{"type": "text", "text": text}],
                "isError": bool(is_error),
            },
        })
        return
    send({
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": "Method not found: " + str(method)},
    })


def main():
    for raw in sys.stdin.buffer:
        line = raw.decode("utf8", errors="replace").strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue
        if isinstance(msg, dict):
            handle(msg)


if __name__ == "__main__":
    main()
