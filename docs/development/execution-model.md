# AgentManager 第二阶段执行模型 / AgentManager Phase 2 Execution Model

[中文](#zh) · [English](#en)

<a id="zh"></a>

## 中文

### 目标与边界

第二阶段把 `TaskContract` 变成可执行的并行运行时：每个任务使用独立 git worktree、`agent/<task-id>` 分支和 cwd，调用本机 Agent CLI，捕获 patch，人工确认后按拓扑序应用回主分支。

第二阶段不做自动语义合并，不引入 Weave、Mergiraf 或 `git apply --3way`，不自动启用 rerere。Qoder 适配器在官方非交互 CLI 契约确认前保持占位。

### 调度策略

1. 根据 `depends_on` 计算拓扑层；同层可并行，跨层等待前层全部结束。
2. 并发默认 4，硬上限 8；UI 和 CLI 都拒绝超出范围。
3. 同层任务的 `write_scope` 发生交集时，只允许一个任务占用该范围，其他任务排队并记录 `shared write_scope` 原因。
4. 每个任务依次执行：创建 worktree、调用适配器、检查范围、捕获 patch、清理 worktree。
5. 单任务失败只标记该任务 `failed`，不中断其他任务；失败 worktree 默认保留供人工检查。

### 范围与 patch

- worktree 必须位于主仓库兄弟目录：`<repo>-wt-<task_id>`。
- Agent 完成后用 `git status --porcelain -z` 获取实际改动文件，与 `write_scope` glob 比较；任何越界都判定失败。
- patch 使用 `git add -A` 和 `git diff --cached --binary` 捕获，保留 untracked 文件列表。
- patch、stdout/stderr 日志、worktree 状态分别写入 run 目录；日志按已知密钥脱敏。

### 合并策略

- 只应用状态为 `done` 且存在 patch 的任务，顺序遵循拓扑序。
- 每个 patch 先执行 `git apply --check`；失败即标记 `conflict`、保留 patch 并停止，等待人工处理。
- 冲突报告包含冲突文件、当前 patch、此前可能冲突的 patch 路径和人工建议。
- `validation` 命令默认不执行；只有用户显式开启 `--run-validation` 或 UI 开关后才运行。
- 合并不会创建提交，也不会自动选择冲突一侧；人工处理后再重新校验或合并。

### CLI 隔离

Claude Code 与 Codex 子进程只获得系统运行所需环境变量和显式配置的 Base URL/API Key。`HOME`、`USERPROFILE`、`CLAUDE_CONFIG_DIR`、`CODEX_HOME`、`TEMP`、`TMP` 指向临时空目录，环境代理不继承。因此适配器不会读取 `~/.claude`、`~/.codex` 或其他 Agent 的全局配置。

### 验证限制

本轮的并行、串行降级、范围越界、结构化错误、冲突和清理失败均使用 Fake adapter 与真实临时 git 仓库验证。真实 Claude Code / Codex CLI 未在本轮验证，需要用户在本机配置显式环境凭据后自测；Fake 结果不代表真实 Agent 能力。

<a id="en"></a>

## English

### Goal and boundary

Phase 2 turns `TaskContract` objects into an executable parallel runtime. Each task gets an independent git worktree, an `agent/<task-id>` branch, and its own cwd. It invokes a local agent CLI, captures a patch, and applies approved patches back to the main branch in topological order.

Phase 2 does not perform automatic semantic merging, does not include Weave or Mergiraf, and never uses `git apply --3way` or enables rerere automatically. The Qoder adapter remains a placeholder until its official non-interactive CLI contract is confirmed.

### Scheduling

1. Topological layers are computed from `depends_on`. Tasks in one layer may run in parallel; the next layer waits for the current layer to finish.
2. Concurrency defaults to 4 and is capped at 8. Both UI and CLI reject values outside that range.
3. When same-layer tasks have overlapping `write_scope` patterns, only one may own the scope at a time. Others queue with a `shared write_scope` reason.
4. Each task runs through worktree creation, adapter execution, scope validation, patch capture, and worktree cleanup.
5. A task failure affects only that task. Other tasks continue, and failed worktrees are kept for inspection by default.

### Scope and patches

- Worktrees must be sibling directories named `<repo>-wt-<task_id>`.
- After the agent finishes, `git status --porcelain -z` supplies the actual changed paths. Any path outside `write_scope` fails the task.
- Patches are captured with `git add -A` and `git diff --cached --binary`; untracked files are recorded separately.
- Patches, stdout/stderr logs, and worktree state are written under the run directory. Logs redact known secrets.

### Merge policy

- Only tasks in `done` state with a patch are eligible, in topological order.
- Every patch runs through `git apply --check` first. A failure marks the task `conflict`, preserves the patch, and stops for human review.
- Conflict reports include conflicting files, the current patch, prior potentially conflicting patch paths, and manual guidance.
- `validation` commands are disabled by default and run only when the user explicitly enables `--run-validation` or the UI switch.
- Merging creates no commit and never chooses a side automatically. Resolve conflicts manually, then revalidate or merge again.

### CLI isolation

Claude Code and Codex subprocesses receive only required system environment variables plus the explicitly configured Base URL and API Key. `HOME`, `USERPROFILE`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `TEMP`, and `TMP` point to empty temporary directories, and proxy variables are not inherited. The adapters therefore do not read `~/.claude`, `~/.codex`, or other agents' global configuration.

### Validation limits

Parallel execution, overlap serialization, scope violations, structured errors, conflicts, and cleanup failures were verified with the Fake adapter and real temporary git repositories. Real Claude Code / Codex CLIs were not verified in this round and require explicit environment credentials on the user's machine. Fake results do not demonstrate real-agent capability.
