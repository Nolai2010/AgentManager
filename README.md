# AgentManager

[中文](#zh) · [English](#en)

**本地优先、模型无关的 AI 软件开发规划—执行—验收工作台**
**Local-first, model-agnostic AI software development planning, execution, and acceptance workbench**

> 让 AI 生成的开发计划，在执行中被证明可靠
> Prove AI-generated development plans reliable through execution.

<a id="zh"></a>

## 中文

AgentManager 是一个本地优先、模型无关的 AI 软件开发规划—执行—验收工作台：你输入一句软件需求，它调用你配置的模型服务生成规格与 3–8 个任务契约，再在隔离 worktree 中执行、审计 patch，并由人工决定是否合并。

它的主线是“规划 → 隔离执行 → 证据审计 → 人工验收 → 质量反馈”。当前版本不会替你做自动语义合并，也不会自行启动未授权的 Agent CLI。

### 它能做什么

- 配置 Base URL、API Key 和模型名，并探测模型服务对结构化输出的支持程度。
- 输出规格、原子任务、验收条件、允许修改的 glob 范围、依赖关系、停止规则和验证命令。
- 用代码定义的 schema 检查每次返回；不支持严格结构化输出时，自动改为校验并最多重试两次。
- 需求缺少业务规则或状态流转信息时，输出最少待澄清问题，不替你做决定。
- 把规格、任务、校验结果和脱敏原始返回保存到本地，方便编辑、对比和跨会话继续。
- 提供 8 个脱敏 eval 用例，记录首次通过率、人工修改分钟数、无关字段率、token 成本，以及独立的 `structural_pass`、`semantic_pass`、`execution_pass`；支持 `eval compare` 并排比较同一需求的不同模型或 Skill 配置，同时记录模型、provider、Agent、Skill 哈希、任务类型、并发与环境归因字段。

### 运行环境

- Windows 10/11，Python 3.11–3.14。
- 一个兼容 OpenAI Chat Completions 接口的模型服务。
- 不需要 Node.js、.NET、数据库或账号。

### 安装与启动

在仓库根目录打开 PowerShell：

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
python -m agentmanager
```

启动后填写 Base URL、API Key 和模型名。API Key 默认只保留在当前程序内存中；只有勾选“记住密钥”后，才会用 Windows DPAPI 加密保存到本机自己的设置目录。

### 输出是什么意思

一次规划会生成一个本地 run，包含：

- `request.md`：你输入的原始需求。
- `spec.md`：目标、需求清单、非目标和假设。
- `tasks.md`：任务契约，包含验收条件、写入范围、依赖、停止规则和验证命令。
- `result.json`：结构化结果。
- `validation.json`：schema 与语义校验结果。
- `raw.json`：经过密钥脱敏的模型原始返回。
- `run.json`：模型、能力档位、尝试次数和 token 使用量。

任务中的 `validation` 命令默认不执行，统一记录为 `NOT_RUN`；只有显式开启后才执行，并按 `NOT_RUN / FAILED / PASSED / ERROR` 四态记录。`ERROR` 表示验证过程自身出错，不等同于业务验证失败。

### 结构化输出档位

界面会明确显示当前档位：

- `STRICT_SCHEMA`：服务接受严格 JSON Schema，输出仍由 Pydantic 复核。
- `JSON_SCHEMA`：服务接受 JSON Schema，校验失败时最多重试两次。
- `VALIDATOR_RETRY`：服务不支持结构化格式，由代码提供 schema 并硬校验，失败时最多重试两次。

认证失败、限流和网络错误会直接显示，不会被误判为“不支持”。

### 测试

```powershell
python -m unittest discover -s tests -v
python -m agentmanager schema check
```

测试包含本地假模型服务，用来验证严格模式、降级、错误回灌、重试上限、出站白名单和密钥脱敏。

### 运行 eval

先在界面中保存模型配置，再运行：

```powershell
python -m agentmanager eval run --suite eval/cases/v1.json --out eval/results/v1
```

结果写入 CSV 和每个用例的 run 目录。首次通过率由本地规则计算；人工修改分钟数需要评审人填写。模型服务没有返回 token 用量时，成本会明确记录为 `unknown`，不会伪造为零。

`eval/cases/v2.json` 提供 32 条 fake 用例与 `rubric_version=2.0`，覆盖 CRUD、权限、状态机、异常流程、迁移、复杂依赖、模糊/冲突输入、跨模块与文档任务。`eval compare` 可传入多个 `--run`，输出越界率、冲突率、四态分布、人工分钟均值/中位数，并明确提示“小样本不下统计显著性结论”。Fake 结果不计入 `execution_pass`。

### 开发与可复现构建

```powershell
python -m pip install -e ".[dev]"
python scripts/reproducible_build.py
```

脚本先校验 `requirements.lock` 全部为精确版本，再调用 PyInstaller，最后生成 `dist/SHA256SUMS.txt`。只校验现有产物可加 `--skip-build`。贡献规范见 [CONTRIBUTING.md](CONTRIBUTING.md)。

### Windows 打包

```powershell
pyinstaller --noconfirm --clean AgentManager.spec
```

可运行文件位于 `dist/AgentManager/AgentManager.exe`。这是便携目录包，不包含自动更新或安装服务。

### 安全与隐私

- 只连接你配置的 Base URL，禁用重定向和环境代理。
- 不读取其他 AI Agent 的配置或凭据。
- 无遥测、账号、云同步、数据库和自动更新。
- API Key 不进入日志、CSV 或本地规划结果。

详细边界见 [SECURITY.md](SECURITY.md)。

### 文档布局

- [AGENTS.md](AGENTS.md)：开发命令和仓库约定。
- [docs/index.md](docs/index.md)：文档索引。
- [docs/development/acceptance-standard.md](docs/development/acceptance-standard.md)：第一阶段验收口径。
- [docs/development/execution-model.md](docs/development/execution-model.md)：第二阶段调度、审计、四态与合并模型。
- [docs/competitors.md](docs/competitors.md)：指定版本竞品证据审计与未核实清单。
- [official-website/index.html](official-website/index.html)：支持中英切换的 GitHub Pages 单页静态官网。

### 第二阶段能力

- 每个任务在兄弟目录的独立 git worktree 和 `agent/<task-id>` 分支中运行。
- 同层任务并行，依赖跨层串行；`write_scope` 交集自动排队。并发默认 4，硬上限 8。
- Agent 输出必须通过结构化解析；越界修改判定失败并保留现场。
- patch 捕获后由人工审查，按拓扑序 `git apply --check` 并应用；冲突即停止，不自动合并。
- `validation` 命令默认关闭，仅在显式开启后执行。

### 四层保证与已知限制

| 安全层次 | 本阶段保证 |
| --- | --- |
| 执行期间禁止 Agent 越权写入 | **不提供** |
| 执行结束后发现越权修改 | 可以保证 |
| 未通过检查禁止进入主工作区 | 可以保证 |
| 未通过检查自动恢复原始工作区 | 本阶段不实现 |

AgentManager 不依赖 Agent Hooks 实现越界检测；通过独立 Worktree、执行前后 Git 状态审计和合并门禁，将未经验证的修改阻止在主工作区之外。

主工作区在整个执行阶段保持只读。所有 Agent 改动只发生在任务专属 Worktree 内；越界改动随该 Worktree 一并保留或丢弃，主工作区从未被污染，因此不存在“恢复主工作区”这一步。失败现场按原方案 keep_on_failure 保留，由用户手动清理 Worktree。

```powershell
python -m agentmanager run --spec runs/<id>/spec.json --repo . --adapter fake
python -m agentmanager worktree list --repo .
python -m agentmanager worktree clean --all --repo .
python -m agentmanager patch show --run <id> --task T01
python -m agentmanager merge --run <id> --repo .
python -m agentmanager eval compare --run <id-a> --run <id-b>
python -m agentmanager export --run <id> --task T01 --out task-export
```

真实 Claude Code / Codex CLI 本轮未验证；适配器隔离全局配置，只使用显式环境凭据。详见 [第二阶段执行模型](docs/development/execution-model.md#zh)。

### 已实现能力与下一阶段

已实现：需求规划、隔离 worktree 执行、执行前后审计、patch 人工合并、验证四态、eval 对比和任务契约导出。

下一阶段真实待办：真实 Claude Code / Codex CLI 兼容性验证、意图复核体验、真实用户 eval 数据。插件市场、手机端和自动语义合并仍未列入当前阶段；当前版本没有全局 YOLO 开关。

<a id="en"></a>

## English

AgentManager is a local-first, model-agnostic AI software development planning, execution, and acceptance workbench. You enter a requirement, it uses your configured model service to produce a specification and 3–8 task contracts, then executes them in isolated worktrees, audits the patches, and leaves the merge decision to you.

Its product loop is “plan → isolated execution → evidence audit → human acceptance → quality feedback”. The current version does not perform automatic semantic merging and does not start an agent CLI without authorization.

### What it does

- Configures a Base URL, API Key, and model name, then probes the service's structured-output support.
- Produces a specification, atomic tasks, acceptance criteria, allowed glob write scopes, dependencies, stop rules, and validation commands.
- Validates every response against a code-defined schema. If strict structured output is unavailable, it automatically uses validation with at most two retries.
- Returns the smallest useful set of clarification questions when business rules or state transitions are missing, instead of guessing.
- Saves specifications, tasks, validation results, and redacted raw responses locally for editing, diffing, and cross-session recovery.
- Includes 8 desensitized eval cases and records first-pass rate, manual editing minutes, unrelated-field rate, token cost, and independent `structural_pass`, `semantic_pass`, and `execution_pass` columns. `eval compare` places runs for the same requirement side by side across models or Skill configurations, with model, provider, agent, Skill hash, task type, concurrency, and environment attribution.

### Requirements

- Windows 10/11 and Python 3.11–3.14.
- A model service compatible with the OpenAI Chat Completions API.
- No Node.js, .NET, database, or account required.

### Install and run

Open PowerShell in the repository root:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
python -m agentmanager
```

Enter your Base URL, API Key, and model name. The API Key stays in memory by default. It is encrypted with Windows DPAPI in AgentManager's local settings directory only when you select “Remember key”.

### Understanding the output

Each planning run creates a local folder containing:

- `request.md`: your original requirement.
- `spec.md`: goals, requirements, non-goals, and assumptions.
- `tasks.md`: task contracts with acceptance criteria, write scopes, dependencies, stop rules, and validation commands.
- `result.json`: the structured result.
- `validation.json`: schema and semantic validation results.
- `raw.json`: the model response with known API Keys redacted.
- `run.json`: model, capability mode, attempt count, and token usage.

The `validation` commands are disabled by default and recorded as `NOT_RUN`. They run only after explicit opt-in and are recorded with the four-state `NOT_RUN / FAILED / PASSED / ERROR` model. `ERROR` means the validation process itself failed, not that a business assertion failed.

### Structured-output modes

The interface always shows the active mode:

- `STRICT_SCHEMA`: the service accepts strict JSON Schema; Pydantic still validates the result.
- `JSON_SCHEMA`: the service accepts JSON Schema; validation failures trigger at most two retries.
- `VALIDATOR_RETRY`: the service does not support structured formats; code supplies the schema and validates every result, with at most two retries.

Authentication failures, rate limits, and network errors are shown directly and are never misclassified as unsupported structured output.

### Tests

```powershell
python -m unittest discover -s tests -v
python -m agentmanager schema check
```

The tests use a local fake model service to verify strict mode, fallback, error feedback, retry limits, the outbound allowlist, and secret redaction.

### Run eval

Save your model configuration in the interface, then run:

```powershell
python -m agentmanager eval run --suite eval/cases/v1.json --out eval/results/v1
```

Results are written to a CSV file and one run directory per case. First-pass rate is calculated by local rules. A reviewer must enter manual editing minutes. If the service does not return token usage, cost is recorded as `unknown`, never fabricated as zero.

`eval/cases/v2.json` provides 32 fake cases with `rubric_version=2.0`, covering CRUD, permissions, state machines, error flows, migrations, complex dependencies, ambiguous/conflicting inputs, cross-module work, and documentation. `eval compare` accepts multiple `--run` values and reports violation rate, conflict rate, four-state distribution, and mean/median manual minutes, with an explicit small-sample notice. Fake results never count as `execution_pass`.

### Development and reproducible build

```powershell
python -m pip install -e ".[dev]"
python scripts/reproducible_build.py
```

The script validates exact pins in `requirements.lock`, runs PyInstaller, and writes `dist/SHA256SUMS.txt`. Use `--skip-build` to validate and hash existing artifacts only. See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution rules.

### Windows packaging

```powershell
pyinstaller --noconfirm --clean AgentManager.spec
```

The executable is located at `dist/AgentManager/AgentManager.exe`. This is a portable directory package with no auto-updater or installation service.

### Security and privacy

- Connects only to your configured Base URL; redirects and environment proxies are disabled.
- Does not read other AI agents' configuration or credentials.
- Includes no telemetry, accounts, cloud sync, database, or automatic updates.
- Never writes API Keys to logs, CSV files, or local planning results.

See [SECURITY.md](SECURITY.md) for the full boundary.

### Documentation map

- [AGENTS.md](AGENTS.md): development commands and repository conventions.
- [docs/index.md](docs/index.md): documentation index.
- [docs/development/acceptance-standard.md](docs/development/acceptance-standard.md): Phase 1 acceptance criteria.
- [docs/development/execution-model.md](docs/development/execution-model.md): Phase 2 scheduling, audit, four-state validation, and merge model.
- [docs/competitors.md](docs/competitors.md): revision-specific competitor evidence audit and unverified list.
- [official-website/index.html](official-website/index.html): bilingual single-page website for GitHub Pages.

### Phase 2 capabilities

- Each task runs in an independent sibling git worktree on an `agent/<task-id>` branch.
- Same-layer tasks run in parallel and dependent layers run serially. Overlapping `write_scope` patterns queue automatically. Concurrency defaults to 4 and is capped at 8.
- Agent output must parse as structured data. Out-of-scope changes fail the task and preserve the scene.
- Captured patches require human review and are applied in topological order after `git apply --check`. Conflicts stop the merge; no automatic merge is performed.
- `validation` commands are disabled by default and run only when explicitly enabled.

### Four guarantee layers and known limits

| Security layer | Phase 2 guarantee |
| --- | --- |
| Prevent out-of-scope writes during execution | **Not provided** |
| Detect out-of-scope changes after execution | Guaranteed |
| Prevent unchecked changes from entering the main workspace | Guaranteed |
| Automatically restore the original workspace after a failed check | Not implemented in this phase |

AgentManager does not rely on agent hooks for scope-drift detection. Independent worktrees, pre/post Git-state audits, and a merge gate keep unverified changes outside the main workspace.

The main workspace remains read-only throughout execution. All agent changes stay in task-specific worktrees; out-of-scope changes are kept or discarded with that worktree. The main workspace is never polluted, so there is no “restore main workspace” step. Failure scenes are preserved with `keep_on_failure`, and users clean up worktrees manually.

```powershell
python -m agentmanager run --spec runs/<id>/spec.json --repo . --adapter fake
python -m agentmanager worktree list --repo .
python -m agentmanager worktree clean --all --repo .
python -m agentmanager patch show --run <id> --task T01
python -m agentmanager merge --run <id> --repo .
python -m agentmanager eval compare --run <id-a> --run <id-b>
python -m agentmanager export --run <id> --task T01 --out task-export
```

Real Claude Code / Codex CLIs were not verified in this round. Adapters isolate global configuration and use only explicit environment credentials. See the [Phase 2 execution model](docs/development/execution-model.md#en).

### Implemented capabilities and next phase

Implemented: requirement planning, isolated worktree execution, pre/post execution audits, manual patch merging, four-state validation, eval comparison, and task-contract export.

Real next-phase work: compatibility validation with the official Claude Code and Codex CLIs, intent-review UX, and real-user eval data. A plugin marketplace, mobile clients, and automatic semantic merging remain outside the current phase. There is no global YOLO switch.
