"""antigravity2codex (a2c): Antigravity plans and reviews; Codex executes in an isolated Git worktree."""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid

RESULT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "status": {"type": "string", "enum": ["done", "blocked", "needs_input"]},
        "summary": {"type": "string"},
        "changed_files": {"type": "array", "items": {"type": "string"}},
        "checks": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "command": {"type": "string"},
                    "exit_code": {"type": "integer"},
                    "note": {"type": "string"},
                },
                "required": ["command", "exit_code", "note"],
            },
        },
        "risks": {"type": "array", "items": {"type": "string"}},
        "questions": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["status", "summary", "changed_files", "checks", "risks", "questions"],
}

DEFAULT_CODEX = Path.home() / ".codex" / "plugins" / ".plugin-appserver" / "codex.exe"
DEFAULT_GIT = (
    Path(r"C:\Program Files\Git\cmd\git.exe"),
    Path(r"C:\Program Files (x86)\Git\cmd\git.exe"),
)
DEFAULT_HOME = Path(os.environ.get("A2C_HOME", str(Path.home() / ".a2c")))
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
GUARD_PROMPT = (
    "Execution rules: stay strictly inside the current working directory. "
    "Never run git push, never touch files outside this worktree, "
    "never install executables or delete external directories, "
    "and report exact check results using the JSON schema.\n\n"
)


def find_git():
    found = shutil.which("git.exe" if os.name == "nt" else "git")
    if found:
        return found
    for candidate in DEFAULT_GIT:
        if candidate.is_file():
            return str(candidate)
    raise RuntimeError("git not found in PATH")


def find_codex(explicit=None):
    candidates = []
    if explicit:
        candidates.append(explicit)
    if os.environ.get("CODEX_BIN"):
        candidates.append(os.environ["CODEX_BIN"])
    found = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if found:
        candidates.append(found)
    if os.name == "nt":
        candidates.append(str(DEFAULT_CODEX))
    for item in candidates:
        path = Path(item)
        if path.is_file():
            return str(path.resolve())
    raise RuntimeError("codex CLI not found; install Codex CLI, set CODEX_BIN, or pass --codex")


def git(root, *args, raw=False):
    out = subprocess.check_output(
        [find_git(), "--no-optional-locks", "-C", str(root), *args],
        stderr=subprocess.DEVNULL, timeout=30, creationflags=FLAGS,
    ).decode("utf8", errors="replace")
    return out if raw else out.strip()


def repo_state(root):
    branch = git(root, "branch", "--show-current")
    head = git(root, "rev-parse", "--verify", "HEAD") if (
        not branch or git(root, "branch", "--list", branch)) else "unborn"
    dirty = git(root, "status", "--porcelain", "-uall").splitlines()
    return dict(branch=branch or "detached", head=head, dirty_count=len(dirty))


def read_task(target):
    path = Path(target)
    if path.is_file():
        text = path.read_text(encoding="utf-8-sig").strip()
    else:
        text = str(target).strip()
    if not text:
        raise SystemExit("task is empty")
    return text


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def load_result(path):
    if not path.is_file():
        return None
    try:
        return read_json(path)
    except ValueError:
        return None


def extract_thread_id(events_path):
    if not events_path.is_file():
        return None
    for line in events_path.read_text(encoding="utf8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        for key in ("thread_id", "session_id"):
            value = event.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        thread = event.get("thread")
        if isinstance(thread, dict) and isinstance(thread.get("id"), str):
            return thread["id"].strip()
    return None


def classify_error(stderr_bytes):
    # 避免落盘原始 stderr，防止回显任务正文或凭据
    low = (stderr_bytes or b"").lower()
    if b"unexpected argument" in low or b"unknown feature" in low:
        return "unsupported Codex CLI flags"
    if b"401" in low or b"unauthorized" in low:
        return "check codex login status"
    if b"429" in low or b"usage limit" in low:
        return "quota or rate limit"
    if b"connection" in low or b"stream disconnected" in low:
        return "connection failed"
    return "check CLI version, sandbox permissions, and login"


def capture_changes(target, base_head, run_dir, round_num):
    head_after = git(target, "rev-parse", "--verify", "HEAD")
    # 仅在隔离工作树暂存全部改动，让新建文件内容也进入补丁，并以基线为唯一对比点
    git(target, "add", "-A")
    patch = git(target, "diff", "--cached", "--binary", base_head, raw=True)
    patch_file = run_dir / ("changes-r%d.patch" % round_num)
    patch_file.write_text(patch, encoding="utf8")
    files = git(target, "diff", "--cached", "--name-status", base_head).splitlines()
    return dict(head_after=head_after, patch=str(patch_file), files=files,
                diff_stat=git(target, "diff", "--cached", "--stat", base_head))


def invoke_codex(command, cwd, prompt_text, events_path, timeout):
    start = time.time()
    with events_path.open("w", encoding="utf8") as out:
        run = subprocess.run(
            command, cwd=str(cwd), input=prompt_text.encode("utf8"),
            stdout=out, stderr=subprocess.PIPE, timeout=timeout,
            creationflags=FLAGS,
        )
    return run.returncode, round(time.time() - start, 2), run.stderr


def runs_root(args):
    return args.out_dir.resolve() if args.out_dir else (DEFAULT_HOME.resolve() / "runs")


def load_meta(args, run_id):
    if not RUN_ID_RE.fullmatch(run_id):
        raise SystemExit("invalid run id")
    run_dir = runs_root(args) / run_id
    meta_path = run_dir / "meta.json"
    if not meta_path.is_file():
        raise SystemExit("run not found: " + run_id)
    return run_dir, meta_path, read_json(meta_path)


def cmd_doctor(args):
    report = dict(python=sys.version.split()[0], home=str(DEFAULT_HOME.resolve()),
                  git=None, codex=None, codex_version=None, codex_login=None, ok=False)
    try:
        report["git"] = find_git()
        report["git_version"] = subprocess.check_output(
            [report["git"], "--version"], stderr=subprocess.DEVNULL,
            timeout=10, creationflags=FLAGS,
        ).decode("utf8", errors="replace").strip()
    except (OSError, RuntimeError, subprocess.SubprocessError) as err:
        report["git_error"] = str(err)
    try:
        exe = find_codex(args.codex)
        report["codex"] = exe
        report["codex_version"] = subprocess.check_output(
            [exe, "--version"], stderr=subprocess.DEVNULL,
            timeout=10, creationflags=FLAGS,
        ).decode("utf8", errors="replace").strip()
        login = subprocess.run(
            [exe, "login", "status"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=10, creationflags=FLAGS,
        )
        # 仅返回登录状态摘要，避免泄露多余环境信息
        msg = (login.stdout or login.stderr).decode("utf8", errors="replace").strip().splitlines()
        report["codex_login"] = msg[0] if msg else ("ok" if login.returncode == 0 else "not_logged_in")
        report["codex_login_ok"] = login.returncode == 0
    except (OSError, RuntimeError, subprocess.SubprocessError) as err:
        report["codex_error"] = str(err)
    report["ok"] = bool(report.get("git") and report.get("codex") and report.get("codex_login_ok"))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["ok"] else 1)


def execute_run(args, mode):
    root = args.repo.resolve(strict=True)
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise SystemExit("specify repository root")
    state = repo_state(root)
    if state["head"] == "unborn":
        raise SystemExit("repository has no commits yet")
    task_text = read_task(args.task)
    exe = find_codex(args.codex)
    run_id = args.run_id or (datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    if not RUN_ID_RE.fullmatch(run_id):
        raise SystemExit("invalid run id")
    out_root = runs_root(args)
    out_root.mkdir(parents=True, exist_ok=True)
    run_dir = out_root / run_id
    run_dir.mkdir(exist_ok=False)

    schema_path = run_dir / "result.schema.json"
    write_json(schema_path, RESULT_SCHEMA)
    (run_dir / "task-r1.md").write_text(task_text + "\n", encoding="utf8")

    worktree = None
    branch = None
    target = root
    if mode == "write":
        worktree = run_dir / "worktree"
        branch = "a2c/" + run_id
        subprocess.run(
            [find_git(), "-C", str(root), "worktree", "add", "-b", branch, str(worktree), state["head"]],
            check=True, timeout=60, creationflags=FLAGS,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        target = worktree

    result_path = run_dir / "result-r1.json"
    events_path = run_dir / "events-r1.jsonl"
    sandbox = "workspace-write" if mode == "write" else "read-only"
    command = [exe, "-a", "never", "exec", "-s", sandbox, "-C", str(target),
               "--json", "--output-schema", str(schema_path), "-o", str(result_path)]
    if mode == "read-only":
        command.append("--ephemeral")
    if args.model:
        command.extend(["-m", args.model])
    command.append("-")

    returncode, elapsed, stderr_bytes = invoke_codex(
        command, target, GUARD_PROMPT + task_text, events_path, args.timeout)
    thread_id = extract_thread_id(events_path)
    result = load_result(result_path)
    changes = capture_changes(target, state["head"], run_dir, 1) if mode == "write" else None

    round_info = dict(
        round=1, exit_code=returncode, elapsed_seconds=elapsed,
        result_file=str(result_path), events_file=str(events_path),
        changes=changes,
        error=classify_error(stderr_bytes) if returncode else None,
        status=result.get("status") if isinstance(result, dict) else "no_result",
    )
    meta = dict(
        run_id=run_id, repo=str(root), mode=mode, branch=branch,
        worktree=str(worktree) if worktree else None,
        base=state, max_rounds=args.max_rounds, thread_id=thread_id,
        model=args.model, codex_exe=exe,
        utc=datetime.datetime.utcnow().isoformat() + "Z",
        rounds=[round_info],
    )
    write_json(run_dir / "meta.json", meta)
    print(json.dumps(dict(run_id=run_id, run_dir=str(run_dir), branch=branch,
                          worktree=meta["worktree"], thread_id=thread_id,
                          exit_code=returncode, elapsed_seconds=elapsed,
                          status=round_info["status"], error=round_info["error"],
                          result=result, changes=changes), ensure_ascii=False, indent=2))
    raise SystemExit(1 if returncode else 0)


def cmd_fix(args):
    run_dir, meta_path, meta = load_meta(args, args.run_id)
    if meta["mode"] != "write" or not meta.get("worktree"):
        raise SystemExit("fix only supports write-mode runs")
    if not meta.get("thread_id"):
        raise SystemExit("missing thread_id; cannot resume")
    next_round = len(meta["rounds"]) + 1
    if next_round > meta["max_rounds"]:
        raise SystemExit("max rounds reached (%d)" % meta["max_rounds"])
    prompt_text = read_task(args.task)
    (run_dir / ("task-r%d.md" % next_round)).write_text(prompt_text + "\n", encoding="utf8")

    schema_path = run_dir / "result.schema.json"
    result_path = run_dir / ("result-r%d.json" % next_round)
    events_path = run_dir / ("events-r%d.jsonl" % next_round)
    exe = find_codex(args.codex or meta.get("codex_exe"))
    command = [exe, "-a", "never", "exec", "resume", meta["thread_id"],
               "--json", "--output-schema", str(schema_path), "-o", str(result_path)]
    if args.model or meta.get("model"):
        command.extend(["-m", args.model or meta.get("model")])
    command.append("-")

    target = Path(meta["worktree"])
    returncode, elapsed, stderr_bytes = invoke_codex(
        command, target, prompt_text, events_path, args.timeout)
    result = load_result(result_path)
    changes = capture_changes(target, meta["base"]["head"], run_dir, next_round)
    round_info = dict(
        round=next_round, exit_code=returncode, elapsed_seconds=elapsed,
        result_file=str(result_path), events_file=str(events_path),
        changes=changes,
        error=classify_error(stderr_bytes) if returncode else None,
        status=result.get("status") if isinstance(result, dict) else "no_result",
    )
    meta["rounds"].append(round_info)
    write_json(meta_path, meta)
    print(json.dumps(dict(run_id=meta["run_id"], round=next_round, exit_code=returncode,
                          elapsed_seconds=elapsed, status=round_info["status"],
                          error=round_info["error"], result=result, changes=changes),
                     ensure_ascii=False, indent=2))
    raise SystemExit(1 if returncode else 0)


def cmd_list(args):
    root = runs_root(args)
    items = []
    if root.is_dir():
        for path in sorted(root.iterdir(), reverse=True)[:args.limit]:
            meta_path = path / "meta.json"
            if not meta_path.is_file():
                continue
            try:
                meta = read_json(meta_path)
            except ValueError:
                continue
            last = meta["rounds"][-1] if meta.get("rounds") else {}
            items.append(dict(run_id=meta["run_id"], mode=meta["mode"],
                              repo=meta["repo"], branch=meta.get("branch"),
                              rounds=len(meta.get("rounds", [])),
                              status=last.get("status"), utc=meta.get("utc")))
    print(json.dumps(items, ensure_ascii=False, indent=2))


def cmd_status(args):
    if not args.run_id:
        args.limit = 10
        cmd_list(args)
        return
    _, _, meta = load_meta(args, args.run_id)
    last = meta["rounds"][-1]
    result = load_result(Path(last["result_file"]))
    print(json.dumps(dict(meta=meta, last_result=result), ensure_ascii=False, indent=2))


def cmd_diff(args):
    _, _, meta = load_meta(args, args.run_id)
    last = meta["rounds"][-1]
    changes = last.get("changes")
    if not changes:
        raise SystemExit("no changes recorded for this run")
    patch = Path(changes["patch"])
    if changes.get("files"):
        print("Changed files (vs base):")
        for item in changes["files"]:
            print("  " + item)
        print()
    text = patch.read_text(encoding="utf8", errors="replace") if patch.is_file() else ""
    print(text if text.strip() else "(no changes)")


def cmd_clean(args):
    _, meta_path, meta = load_meta(args, args.run_id)
    wt = meta.get("worktree")
    if not wt:
        raise SystemExit("run has no worktree")
    wt_path = Path(wt)
    if not wt_path.exists():
        print("worktree already removed: " + wt)
        return
    dirty = git(wt_path, "status", "--porcelain", "-uall").splitlines()
    if dirty and not args.discard:
        raise SystemExit("worktree has uncommitted changes; pass --discard to remove it")
    cmd = [find_git(), "-C", meta["repo"], "worktree", "remove"]
    if args.discard:
        cmd.append("--force")
    cmd.append(str(wt_path))
    subprocess.run(cmd, check=True, timeout=30, creationflags=FLAGS)
    meta["worktree_removed"] = True
    write_json(meta_path, meta)
    print("removed worktree (branch preserved): " + str(meta.get("branch")))


def main():
    parser = argparse.ArgumentParser(prog="a2c", description="Antigravity plans and reviews; Codex executes.")
    parser.add_argument("--out-dir", type=Path, help="override runs directory (default: ~/.a2c/runs)")
    parser.add_argument("--codex", help="explicit path to codex executable")
    sub = parser.add_subparsers(dest="action", required=True)

    p_doc = sub.add_parser("doctor", help="check python, git, codex CLI and login")
    p_doc.set_defaults(func=cmd_doctor)

    for name, mode, help_text in (
        ("run", "write", "run Codex in an isolated Git worktree"),
        ("ask", "read-only", "run a read-only ephemeral Codex check"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("repo", type=Path)
        p.add_argument("task", help="task text or path to UTF-8 task file")
        p.add_argument("--run-id")
        p.add_argument("--model")
        p.add_argument("--timeout", type=int, default=600)
        p.add_argument("--max-rounds", type=int, choices=[1, 2, 3], default=2)
        p.set_defaults(func=lambda a, m=mode: execute_run(a, m))

    p_fix = sub.add_parser("fix", help="resume the Codex session in the same worktree for a follow-up fix")
    p_fix.add_argument("run_id")
    p_fix.add_argument("task", help="fix instruction text or path to UTF-8 file")
    p_fix.add_argument("--model")
    p_fix.add_argument("--timeout", type=int, default=600)
    p_fix.set_defaults(func=cmd_fix)

    p_list = sub.add_parser("list", help="list recent runs")
    p_list.add_argument("--limit", type=int, default=15)
    p_list.set_defaults(func=cmd_list)

    p_stat = sub.add_parser("status", help="show one run or recent runs")
    p_stat.add_argument("run_id", nargs="?")
    p_stat.set_defaults(func=cmd_status)

    p_diff = sub.add_parser("diff", help="show patch and untracked files of a run")
    p_diff.add_argument("run_id")
    p_diff.set_defaults(func=cmd_diff)

    p_clean = sub.add_parser("clean", help="remove a finished worktree (keeps branch)")
    p_clean.add_argument("run_id")
    p_clean.add_argument("--discard", action="store_true", help="remove even with uncommitted changes")
    p_clean.set_defaults(func=cmd_clean)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf8")
    main()
