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

### 不可变审计

每个任务在执行前后分别采集 Git 快照，执行后写入 `runs/<id>/audit/<task_id>-<timestamp>-<nonce>.json`。记录 `base_head`、`pre_clean`、staged/unstaged 文件清单、added/deleted/renamed/untracked/submodule 分类、`changed_files`、`declared_scope`、`glob_matches`、`contract_hash`、时间与 git/Python/OS 版本。文件以独占创建方式写入，重跑生成新文件，不覆盖旧记录。`pre_clean=false` 时任务直接失败，不启动 Agent。

### 四态验证与 drift 边界

- `validation_status` 只使用 `NOT_RUN / FAILED / PASSED / ERROR`。开关关闭时统一为 `NOT_RUN`，不得记 `PASSED`。
- `scope_drift` 是确定性越界判定，失败并写入 `metrics.json`。
- `structural_drift` 只是目录前缀、扩展名、跨模块的启发式指标，固定 `confidence="heuristic"`，不判失败、不阻断合并。
- `intent_review_required` 在命中 `structural_drift` 或人工标记时为 true，UI 标黄提示“需人工确认是否偏离任务意图”。

机器可以确定地发现文件越界，但不能仅凭文件路径确定业务意图错误。跨模块改动可能是合理实现，单文件改动也可能完全改变业务语义。

`metrics.json` 同时记录 model_id、model_version、provider_mode、agent_type、skill_config_hash、task_type、concurrency、env 与 human_edit_minutes（缺失为 `unknown`）。Fake adapter 的 `execution_pass` 永远为 false。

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

### Immutable audit

Each task captures separate Git snapshots before and after execution, then writes `runs/<id>/audit/<task_id>-<timestamp>-<nonce>.json`. The record includes `base_head`, `pre_clean`, staged/unstaged file lists, added/deleted/renamed/untracked/submodule classes, `changed_files`, `declared_scope`, `glob_matches`, `contract_hash`, timestamps, and git/Python/OS versions. Files are created exclusively; reruns create new records and never overwrite old ones. If `pre_clean=false`, the task fails before the agent starts.

### Four-state validation and drift boundary

- `validation_status` uses only `NOT_RUN / FAILED / PASSED / ERROR`. When disabled it is always `NOT_RUN`, never `PASSED`.
- `scope_drift` is a deterministic out-of-scope failure and is written to `metrics.json`.
- `structural_drift` is only a heuristic based on directory prefixes, extensions, and cross-module changes. It always has `confidence="heuristic"`, never fails the task, and never blocks merging.
- `intent_review_required` becomes true when `structural_drift` or a human flag is present. The UI highlights it and asks whether the task intent was preserved.

Machines can deterministically detect file-scope violations, but cannot determine business-intent errors from paths alone. Cross-module changes may be valid, and a single-file change may completely alter business semantics.

`metrics.json` also records model_id, model_version, provider_mode, agent_type, skill_config_hash, task_type, concurrency, env, and human_edit_minutes (`unknown` when missing). Fake adapter `execution_pass` is always false.

### CLI isolation

Claude Code and Codex subprocesses receive only required system environment variables plus the explicitly configured Base URL and API Key. `HOME`, `USERPROFILE`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `TEMP`, and `TMP` point to empty temporary directories, and proxy variables are not inherited. The adapters therefore do not read `~/.claude`, `~/.codex`, or other agents' global configuration.

### Validation limits

Parallel execution, overlap serialization, scope violations, structured errors, conflicts, and cleanup failures were verified with the Fake adapter and real temporary git repositories. Real Claude Code / Codex CLIs were not verified in this round and require explicit environment credentials on the user's machine. Fake results do not demonstrate real-agent capability.
