# AgentManager（智能体协调器） / AgentManager (Agent Coordinator)

[中文](#zh) · [English](#en)

<a id="zh"></a>

## 中文

AgentManager 是一个本机桌面程序：你输入一句软件需求，它调用你自己配置的大模型服务，把需求整理成一份规格和 3–8 个可以逐项验收的任务契约。

它目前只负责“把需求规划清楚”，不会替你启动其他 Agent、修改代码或执行命令。

### 它能做什么

- 配置 Base URL、API Key 和模型名，并探测模型服务对结构化输出的支持程度。
- 输出规格、原子任务、验收条件、允许修改的 glob 范围、依赖关系、停止规则和验证命令。
- 用代码定义的 schema 检查每次返回；不支持严格结构化输出时，自动改为校验并最多重试两次。
- 需求缺少业务规则或状态流转信息时，输出最少待澄清问题，不替你做决定。
- 把规格、任务、校验结果和脱敏原始返回保存到本地，方便编辑、对比和跨会话继续。
- 提供 8 个脱敏 eval 用例，记录首次通过率、人工修改分钟数、无关字段率和 token 成本。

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

任务中的 `validation` 命令只是给后续执行者看的契约。第一阶段不会执行这些命令。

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
- [official-website/index.html](official-website/index.html)：支持中英切换的 GitHub Pages 单页静态官网。

### 第二阶段能力

- 每个任务在兄弟目录的独立 git worktree 和 `agent/<task-id>` 分支中运行。
- 同层任务并行，依赖跨层串行；`write_scope` 交集自动排队。并发默认 4，硬上限 8。
- Agent 输出必须通过结构化解析；越界修改判定失败并保留现场。
- patch 捕获后由人工审查，按拓扑序 `git apply --check` 并应用；冲突即停止，不自动合并。
- `validation` 命令默认关闭，仅在显式开启后执行。

```powershell
python -m agentmanager run --spec runs/<id>/spec.json --repo . --adapter fake
python -m agentmanager worktree list --repo .
python -m agentmanager worktree clean --all --repo .
python -m agentmanager patch show --run <id> --task T01
python -m agentmanager merge --run <id> --repo .
```

真实 Claude Code / Codex CLI 本轮未验证；适配器隔离全局配置，只使用显式环境凭据。详见 [第二阶段执行模型](docs/development/execution-model.md#zh)。

### 后续路线

第二阶段才考虑：启动 Agent CLI、git worktree 与文件隔离、任务执行后的合并、插件市场和手机端。当前版本没有这些功能，也没有全局 YOLO 开关。

<a id="en"></a>

## English

AgentManager is a local desktop application. You enter a software requirement, it calls the model service you configure, and turns the requirement into a specification and 3–8 individually verifiable task contracts.

It only plans the work. It does not start other agents, edit code, or execute commands for you.

### What it does

- Configures a Base URL, API Key, and model name, then probes the service's structured-output support.
- Produces a specification, atomic tasks, acceptance criteria, allowed glob write scopes, dependencies, stop rules, and validation commands.
- Validates every response against a code-defined schema. If strict structured output is unavailable, it automatically uses validation with at most two retries.
- Returns the smallest useful set of clarification questions when business rules or state transitions are missing, instead of guessing.
- Saves specifications, tasks, validation results, and redacted raw responses locally for editing, diffing, and cross-session recovery.
- Includes 8 desensitized eval cases and records first-pass rate, manual editing minutes, unrelated-field rate, and token cost.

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

The `validation` commands are contracts for a future executor. Phase 1 does not execute them.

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
- [official-website/index.html](official-website/index.html): bilingual single-page website for GitHub Pages.

### Phase 2 capabilities

- Each task runs in an independent sibling git worktree on an `agent/<task-id>` branch.
- Same-layer tasks run in parallel and dependent layers run serially. Overlapping `write_scope` patterns queue automatically. Concurrency defaults to 4 and is capped at 8.
- Agent output must parse as structured data. Out-of-scope changes fail the task and preserve the scene.
- Captured patches require human review and are applied in topological order after `git apply --check`. Conflicts stop the merge; no automatic merge is performed.
- `validation` commands are disabled by default and run only when explicitly enabled.

```powershell
python -m agentmanager run --spec runs/<id>/spec.json --repo . --adapter fake
python -m agentmanager worktree list --repo .
python -m agentmanager worktree clean --all --repo .
python -m agentmanager patch show --run <id> --task T01
python -m agentmanager merge --run <id> --repo .
```

Real Claude Code / Codex CLIs were not verified in this round. Adapters isolate global configuration and use only explicit environment credentials. See the [Phase 2 execution model](docs/development/execution-model.md#en).

### Roadmap

Phase 2 may add agent CLI execution, git worktrees and file isolation, controlled merging, a plugin marketplace, and mobile clients. None of these features or a global YOLO switch exists in the current version.
