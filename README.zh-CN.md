# antigravity2codex

[English](README.md) · **简体中文**

**Antigravity 出决策，Codex 来执行。** 一个零依赖插件：让 [Google Antigravity](https://antigravity.google) 负责规划、派活和审查，本机的 [Codex CLI](https://developers.openai.com/codex/cli/) 在独立的 Git 工作树里动手改代码。不用再在两个 AI 之间来回复制粘贴。

```text
你：          "你出方案，让 Codex 去做，审完告诉我。"
Antigravity： 理解意图 → 写好严格的任务单 → 调用 codex_run
Codex：       在临时工作树里改代码 → 跑检查 → 返回结构化 JSON
Antigravity： 看真实补丁 → 自己复跑检查 → 有问题打回续修（最多 2 轮）
你：          "没问题，合进去吧。"
```

---

## 目录

- [为什么要做这个](#为什么要做这个)
- [工作原理](#工作原理)
- [功能特点](#功能特点)
- [环境要求](#环境要求)
- [安装](#安装)
- [使用方法](#使用方法)
- [MCP 工具说明](#mcp-工具说明)
- [独立命令行](#独立命令行)
- [运行记录与回执格式](#运行记录与回执格式)
- [安全机制](#安全机制)
- [配置项](#配置项)
- [在其他 MCP 客户端中使用](#在其他-mcp-客户端中使用)
- [常见问题](#常见问题)
- [已知限制](#已知限制)
- [卸载](#卸载)
- [许可证](#许可证)

## 为什么要做这个

不同模型擅长的事不一样。擅长规划的模型能读懂模糊的意图、拆解任务、把握全局，但容易忽略小细节；擅长执行的模型能严格按指令认真干活，但需要清晰的任务说明。两者搭配效果很好，问题是平时的搭配方式往往是你自己在中间来回复制方案和结果。

antigravity2codex 把这一步省掉了：

- **Antigravity** 负责规划、派活和审查。
- **Codex** 拿到明确的任务单，在安全的沙盒里干活。
- **你** 只需要提目标，以及批准合并、推送这类有副作用的操作。

审查方从不只听执行方的一面之词。每一轮都会留下真实的 Git 补丁和检查命令的退出码，Antigravity 看过这些证据才向你汇报。

## 工作原理

```mermaid
flowchart LR
    U["你：提目标、做审批"] --> A["Antigravity：规划并写任务单"]
    A -->|codex_run| W["独立 Git 工作树（分支 a2c/run_id）"]
    W --> C["Codex CLI：改代码、跑检查、返回 JSON"]
    C -->|codex_diff| R["Antigravity：审查真实补丁"]
    R -->|有问题且还有轮次| F["codex_fix：同一会话、同一工作树续修"]
    F --> C
    R -->|通过或需要你决定| U
    U -->|明确批准| M["合并 / 推送 / 安装"]
```

1. **对齐基线**：先查看目标仓库的分支、`HEAD` 和未提交的改动。
2. **写任务单**：写清目标、允许和禁止修改的文件、正例和反例、要跑的检查命令、遇到什么情况停下。
3. **执行**：`codex_run` 从 `HEAD` 新建工作树和 `a2c/<run_id>` 分支，以 `workspace-write` 沙盒非交互地运行 `codex exec`，并要求 Codex 按固定的 JSON 格式回复。
4. **审查**：`codex_diff` 返回相对于基线提交的完整补丁（包括新建的文件）。Antigravity 逐项审查，能复跑的检查自己再跑一遍。
5. **续修**：还有实质问题时，`codex_fix` 在同一工作树里接着同一个 Codex 会话继续修，默认总共最多 2 轮。
6. **汇报**：你会收到改动摘要、验证证据、遗留风险和待合并的分支。没有你的批准，什么都不会被合并、推送或删除。

## 功能特点

- **自动显示在 Codex 客户端里**：默认通过 Codex `app-server` 执行，每次派活都会自动出现在 Codex Desktop 会话列表里，无需手动建线程或复制 UUID；需要静默后台运行时传 `--headless`（或设 `A2C_ENGINE=cli`）。
- **像插件一样安装**：一条命令就能给 Antigravity 装上包含 7 个工具的 MCP 服务和配套的工作流技能。
- **不碰你的主目录**：每个写任务都在独立的 `git worktree` 里进行。
- **结构化回执**：通过 `--output-schema` 强制 Codex 返回 `status`、`summary`、`changed_files`、`checks`、`risks`、`questions`。
- **补丁完整**：新建的文件也会进补丁，而且始终和最初的基线提交做对比。
- **续修有上限**：续修沿用 Codex 的 `thread_id`，轮次可设为 1～3，默认 2。
- **零依赖**：只有 3 个 Python 文件，只用标准库（Python 3.7+）。
- **也能单独使用**：`a2c.py` 是普通的命令行工具，`mcp_server.py` 可以接入任何支持 stdio 的 MCP 客户端。

## 环境要求

| 依赖 | 说明 |
| --- | --- |
| Python 3.7+ | 只用标准库 |
| Git | 需要支持 `git worktree`，较新的版本都可以 |
| Codex CLI | 已安装并登录，可用 `codex login status` 检查。已用 `codex-cli 0.167.0-alpha.3.2` 测试 |
| Google Antigravity | 插件模式需要。命令行和 MCP 服务不依赖它 |

在 Windows 上，如果 `PATH` 里找不到 `codex`，工具还会去找 Codex 桌面版自带的 CLI：`~/.codex/plugins/.plugin-appserver/codex.exe`。

## 安装

```bash
git clone https://github.com/nengquqiaoxiaoyun/antigravity2codex.git
cd antigravity2codex
python install.py
```

安装脚本会把插件复制到 `~/.gemini/config/plugins/antigravity2codex/`，并生成 `mcp_config.json`，里面写的是当前 Python 解释器和 MCP 服务脚本的绝对路径。

然后检查一下环境，再重新加载 Antigravity：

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

重启 Antigravity（或刷新界面），在 **Customizations → Plugins** 里确认 **antigravity2codex** 已经启用。

安装脚本的选项：

```bash
python install.py --target /custom/plugin/dir   # 安装到其他目录
python install.py --python /path/to/python3     # 指定 MCP 服务使用的解释器
python install.py --uninstall                   # 卸载插件
```

## 使用方法

像平时一样跟 Antigravity 说话就行。插件自带的技能会告诉它什么时候用、怎么用这些工具。

**检查环境**

> 检查一下 Codex 能不能接活。

**只读分析**

> 让 Codex 只读看一下 `C:\work\my-app` 的存储层，列出最大的三个风险。

**实现改动**

> 你规划一下怎么给 `~/work/my-app` 的注册表单加输入校验，让 Codex 在工作树里实现，审完补丁告诉我。

**后续操作**

> 给我看看上一次运行的补丁。
>
> 没问题，把分支 `a2c/<run_id>` 合并到 `main`。
>
> 这次不要了，把工作树清掉。

### 用好它的几个建议

- **先提交**：工作树是从 `HEAD` 切出来的，主目录里没提交的改动 Codex 看不到。
- **说清检查命令**：告诉它项目已有的测试或构建命令，Codex 就会去跑，并报告真实的退出码。
- **限定范围**：说明允许改哪些文件，审查更快，Codex 也不容易跑偏。

## MCP 工具说明

| 工具 | 参数 | 作用 |
| --- | --- | --- |
| `codex_doctor` | — | 报告 Python、Git、Codex CLI 的版本和 Codex 登录状态 |
| `codex_ask` | `repo`、`task`、`title?`、`model?`、`timeout?`、`headless?` | 只读 Codex 检查（默认在 Codex 客户端可见），不写任何文件 |
| `codex_run` | `repo`、`task`、`title?`、`max_rounds?`、`model?`、`timeout?`、`headless?` | 新建工作树和 `a2c/<run_id>` 分支并运行 Codex，返回回执和补丁摘要 |
| `codex_fix` | `run_id`、`task`、`model?`、`timeout?` | 在同一工作树里接着同一会话再做一轮 |
| `codex_status` | `run_id?` | 查看某次运行的元数据和最新回执，不传参数则列出最近的运行 |
| `codex_diff` | `run_id` | 列出改动的文件，并返回相对于基线提交的完整补丁 |
| `codex_clean` | `run_id`、`discard?` | 删除工作树、保留分支。工作树有未提交改动时，除非 `discard` 为 `true`，否则拒绝删除 |

- `repo`：Git 仓库根目录的绝对路径，仓库至少要有一次提交。
- `task`：任务文本，或 UTF-8 任务文件的路径。文本太长时会自动改用临时文件传递。
- `timeout` 单位是秒（30～1800，默认 600）；`max_rounds` 取 1～3（默认 2）。

## 独立命令行

每个 MCP 工具都对应 `a2c.py` 的一个子命令：

```bash
python a2c.py doctor
python a2c.py ask  /path/to/repo "列出 src/ 下的公开函数，标出没有文档字符串的"
python a2c.py run  /path/to/repo ./task.md --max-rounds 2
python a2c.py status            # 最近的运行
python a2c.py status <run_id>   # 某一次运行
python a2c.py diff   <run_id>
python a2c.py fix    <run_id> "拒绝空输入，并重跑已有测试"
python a2c.py clean  <run_id> [--discard]
python a2c.py list --limit 20
```

全局选项：`--out-dir <目录>` 指定运行记录的位置，`--codex <路径>` 指定 Codex 可执行文件。

## 运行记录与回执格式

每次运行的记录都存在仓库之外：

```text
~/.a2c/runs/<run_id>/
├── meta.json             # 仓库、基线提交、分支、工作树、thread_id、各轮记录
├── task-r1.md            # 每一轮的任务单
├── result-r1.json        # Codex 的结构化回执
├── changes-r1.patch      # 相对于基线提交的完整补丁（写任务才有）
├── events-r1.jsonl       # Codex 原始事件流
├── result.schema.json    # Codex 必须遵守的回执格式
└── worktree/             # 独立的工作树（clean 后删除）
```

Codex 的最终回复必须符合下面的格式：

```json
{
  "status": "done | blocked | needs_input",
  "summary": "做了什么",
  "changed_files": ["calc.py", "test_calc.py"],
  "checks": [{ "command": "python test_calc.py", "exit_code": 0, "note": "全部通过" }],
  "risks": [],
  "questions": []
}
```

## 安全机制

| 机制 | 具体做法 |
| --- | --- |
| 沙盒 | 只用 Codex 的 `read-only`（ask）和 `workspace-write`（run），从不使用 `danger-full-access` |
| 隔离 | 写任务在单独的工作树里进行，你的主目录和当前分支不受影响 |
| 审批 | Codex 以 `-a never` 运行，不能中途申请更大的权限 |
| 提示约束 | 每个任务前都会加上规则，禁止 `git push`、改动工作树以外的文件、安装程序和删除外部路径 |
| 轮次上限 | 续修到 `max_rounds` 就停，防止死循环和白白消耗额度 |
| 清理保护 | 工作树有未提交改动时，没有明确的 `discard` 就不会删除 |
| 不自动发布 | 工具本身不会合并、推送或安装任何东西 |
| 日志脱敏 | Codex 的原始错误输出只保存为简短的错误类别 |

Codex 仍然使用你自己的 Codex 账号和额度。合并之前请像对待任何贡献者的代码一样审查补丁。

## 配置项

| 配置 | 默认值 | 作用 |
| --- | --- | --- |
| 环境变量 `CODEX_BIN` / `--codex` | 先找 `PATH`，Windows 上再找 Codex 桌面版自带的 CLI | Codex 可执行文件 |
| 环境变量 `A2C_HOME` / `--out-dir` | `~/.a2c`（运行记录在 `~/.a2c/runs`） | 运行记录和临时任务文件的位置 |
| 环境变量 `A2C_ENGINE` / `--headless` | `desktop`（`app-server`，Codex 客户端可见） | 设为 `cli` 或加 `--headless` 切回静默 `codex exec` |
| `--model` / `model` | Codex 默认模型 | 指定 Codex 模型 |
| `--max-rounds` / `max_rounds` | `2` | 包括续修在内的总轮次（1～3） |
| `--timeout` / `timeout` | `600` | 每次调用 Codex 的超时时间（秒） |

## 在其他 MCP 客户端中使用

`mcp_server.py` 是标准的 stdio MCP 服务，其他客户端也可以接入。配置时指向 Python 解释器和这个脚本即可：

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

目前只在 Antigravity 上测试过。

## 常见问题

| 现象 | 解决办法 |
| --- | --- |
| `codex CLI not found` | 安装 Codex CLI，或把 `CODEX_BIN` 设为它的完整路径 |
| `check codex login status` | 运行 `codex login` |
| `quota or rate limit` | 等 Codex 额度恢复后再试 |
| `unsupported Codex CLI flags` | 升级 Codex CLI。本工具依赖 `exec --output-schema`、`--json`、`-o` 和 `exec resume` |
| `repository has no commits yet` | 先做一次初始提交 |
| `max rounds reached` | 手动审查，或者改好任务单后重新发起一次 `codex_run` |
| Antigravity 里看不到插件 | 重启 Antigravity 或刷新界面，并检查插件目录里有没有 `mcp_config.json` |
| 客户端里工具调用超时 | 把任务拆小，或者在客户端允许的情况下调大 `timeout` |

## 已知限制

- 工作树从最后一次提交切出，不包含未提交的改动。
- 每次 `run` 都会留下一个 `a2c/<run_id>` 分支，不需要时用 `git branch -D` 删掉。
- 每次 MCP 工具调用都要等 Codex 执行完才返回，任务特别长时可能超过客户端的超时限制。
- 已在 Windows 11、Python 3.7、Git 2.47 上测试。macOS 和 Linux 理论上可用，但还没验证过。
- Codex CLI 更新很快，以后的版本如果改了参数，这里可能需要小幅调整。

## 卸载

```bash
python install.py --uninstall
```

`~/.a2c` 里的运行记录会保留，不需要的话请手动删除这个目录。

## 许可证

[MIT](LICENSE)
