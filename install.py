"""Install antigravity2codex as an Antigravity plugin (Windows, macOS, Linux). Standard library only."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
FILES = ["plugin.json", "a2c.py", "mcp_server.py", "README.md", "README.zh-CN.md", "LICENSE"]
SKILL = Path("skills") / "antigravity2codex" / "SKILL.md"


def default_target():
    return Path.home() / ".gemini" / "config" / "plugins" / "antigravity2codex"


def main():
    parser = argparse.ArgumentParser(description="Install the antigravity2codex Antigravity plugin.")
    parser.add_argument("--target", type=Path, default=default_target(),
                        help="plugin directory (default: ~/.gemini/config/plugins/antigravity2codex)")
    parser.add_argument("--python", default=sys.executable,
                        help="Python interpreter the MCP server runs with (default: this interpreter)")
    parser.add_argument("--uninstall", action="store_true", help="remove the installed plugin directory")
    args = parser.parse_args()
    if sys.version_info < (3, 7):
        raise SystemExit("Python 3.7+ is required")

    target = args.target.expanduser().resolve()
    if args.uninstall:
        # 只删除带有本插件清单的目录，防止误删其他路径
        manifest = target / "plugin.json"
        if not manifest.is_file() or json.loads(manifest.read_text(encoding="utf-8")).get("name") != "antigravity2codex":
            raise SystemExit("refusing to remove: %s is not an antigravity2codex plugin" % target)
        shutil.rmtree(str(target))
        print("Removed " + str(target))
        return

    if target == HERE:
        raise SystemExit("target must differ from the source checkout")
    python = Path(args.python).resolve()
    if not python.is_file():
        raise SystemExit("python interpreter not found: " + str(python))

    (target / SKILL.parent).mkdir(parents=True, exist_ok=True)
    for name in FILES:
        source = HERE / name
        if source.is_file():
            shutil.copyfile(str(source), str(target / name))
    shutil.copyfile(str(HERE / SKILL), str(target / SKILL))

    config = {"mcpServers": {"antigravity2codex": {
        "command": str(python),
        "args": ["-I", str(target / "mcp_server.py")],
    }}}
    # 写入无 BOM 的 UTF-8，兼容严格的 JSON 解析
    (target / "mcp_config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    print("Installed antigravity2codex plugin to " + str(target))
    print("MCP server interpreter: " + str(python))
    print("Next: run  python \"%s\" doctor  and restart or refresh Antigravity." % (target / "a2c.py"))


if __name__ == "__main__":
    main()
