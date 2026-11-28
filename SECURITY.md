# 安全说明 / Security Policy

[中文](#zh) · [English](#en)

<a id="zh"></a>

## 中文

### 出站白名单

AgentManager 只访问用户在界面中配置的 Base URL。

- 支持 `http` 和 `https`，推荐 HTTPS；其他协议会被拒绝。
- 请求只能追加到该 Base URL 的路径，不能切换到其他域名、端口或协议。
- Base URL 不得包含用户信息、查询参数或片段。
- HTTP 客户端禁用重定向和环境代理，避免通过 `Location` 或系统代理绕出白名单。
- 不内置供应商地址，不自动发现端点。

自定义模型服务会收到你的需求文本，因此不要把需求发送给不信任的服务。服务商自身如何保存数据不受本程序控制。

### 凭据与本地文件

- 不读取、不解析、不上传任何其他 AI Agent 的配置文件或凭据。
- API Key 默认只在内存中；勾选记住后使用 Windows DPAPI 加密。
- 设置只写入 AgentManager 自己的本机数据目录。
- 日志、CSV、run 文件、异常信息和界面原始返回都会替换已知 API Key。
- 请求头不会保存；原始返回仅指模型响应正文。
- `runs/`、`eval/results/` 和本地设置已加入 `.gitignore`，仍应在分享前检查内容。

### 权限与执行边界

- 没有遥测、账号、云同步、数据库或自动更新。
- 不启动 Agent CLI，不执行任务契约中的 `validation` 命令。
- 不做 worktree、文件隔离、合并或全局 YOLO。
- `write_scope` 和 `stop_rules` 是给人或后续执行者看的任务契约，不代表第一阶段授予了写权限。

### 结构化输出

Pydantic 是 schema 的唯一来源，生成文件不手工修改。所有模型禁止额外字段，状态与优先级等枚举使用 `Literal`。

严格模式探测是实际请求结果，不构成供应商永久支持承诺。若服务后来拒绝格式或返回不合规内容，程序仍会进行本地校验并最多重试两次。

### CLI 调用隔离

- Claude Code 与 Codex 子进程不继承环境代理，只接收系统运行变量和显式传入的 Base URL/API Key。
- `HOME`、`USERPROFILE`、`CLAUDE_CONFIG_DIR`、`CODEX_HOME`、`TEMP`、`TMP` 指向临时空目录。
- 不读取 `~/.claude`、`~/.codex` 或其他 Agent 的全局配置；allowedTools 只从任务 `write_scope` 推导。
- 所有调用都有超时；超时会终止进程树。结构化结果中的 `is_error` 或错误事件即使退出码为 0 也判失败。
- `validation` 命令默认不执行；只有用户显式开启后才在限定 cwd 中运行。

### 四层保证

| 安全层次 | 本阶段能否保证 |
| --- | --- |
| 执行期间禁止 Agent 越权写入 | 不能保证，明确写「不提供」 |
| 执行结束后发现越权修改 | 可以保证 |
| 未通过检查禁止进入主工作区 | 可以保证 |
| 未通过检查自动恢复原始工作区 | 本阶段不实现，需额外设计 |

AgentManager 不依赖 Agent Hooks 实现越界检测；通过独立 Worktree、执行前后 Git 状态审计和合并门禁，将未经验证的修改阻止在主工作区之外。

主工作区在整个执行阶段保持只读。所有 Agent 改动只发生在任务专属 Worktree 内；越界改动随该 Worktree 一并保留或丢弃，主工作区从未被污染，因此不存在「恢复主工作区」这一步。失败现场按原方案 keep_on_failure 保留，由用户手动清理 Worktree。

### 已知限制

- DNS 由操作系统解析；恶意修改本机 DNS 或 hosts 不在本程序防护范围内。
- DPAPI 只保护当前 Windows 用户下的本地密钥文件，不能防御已经控制该账户的恶意程序。
- 第一阶段仅支持 OpenAI-compatible Chat Completions；仅提供 Responses API 的服务不在当前范围内。
- token 成本依赖服务返回的 usage 和用户填写的单价；缺失数据明确记为 `unknown`。
- Git 审计能发现主仓库和任务 worktree 内的变化，但不能观察 Agent 直接写入其他兄弟目录或系统路径的行为；本阶段不是 OS 沙箱。
- patch 正文会脱敏已知密钥的原文、分片、URL 编码和 base64 形式，但实际文件名、未知二进制编码或加密内容中的密钥不在保证范围内。
- 日志每行添加任务与流前缀，降低换行伪造风险；不能防止模型在单行内伪造语义内容。
- patch 默认上限为 10 MiB，Agent 调用默认超时为 900 秒；超时或超限任务失败并保留现场。

### 报告问题

请通过仓库的 GitHub Issues 报告安全问题，不要附上 API Key、完整需求文本或包含凭据的原始返回。

<a id="en"></a>

## English

### Outbound allowlist

AgentManager accesses only the Base URL configured by the user in the interface.

- Supports `http` and `https`; HTTPS is recommended. Other schemes are rejected.
- Requests may append paths to that Base URL but cannot switch domains, ports, or schemes.
- The Base URL must not contain user information, query parameters, or fragments.
- The HTTP client disables redirects and environment proxies so `Location` headers or system proxies cannot bypass the allowlist.
- No vendor endpoints are bundled and no endpoint discovery is performed.

A custom model service receives your requirement text. Do not send requirements to an untrusted service. AgentManager cannot control how that service stores data.

### Credentials and local files

- Does not read, parse, or upload any other AI agent's configuration or credentials.
- API Keys remain in memory by default. Selecting “Remember key” encrypts them with Windows DPAPI.
- Settings are written only to AgentManager's own local data directory.
- Known API Keys are removed from logs, CSV files, run files, error messages, and raw responses shown in the interface.
- Request headers are never saved. Raw responses contain only the model response body.
- `runs/`, `eval/results/`, and local settings are listed in `.gitignore`; inspect their contents before sharing.

### Permission and execution boundary

- No telemetry, accounts, cloud sync, database, or automatic updates.
- Does not start agent CLIs or execute `validation` commands from task contracts.
- No worktrees, file isolation, merging, or global YOLO switch.
- `write_scope` and `stop_rules` are contracts for a human or future executor. They do not grant write permission in Phase 1.

### Structured output

Pydantic is the single source of truth for schemas, and generated files are not edited by hand. Extra fields are forbidden on every model, and enums such as status and priority use `Literal`.

Strict-mode probing reflects an actual request, not a permanent vendor guarantee. If a service later rejects the format or returns noncompliant content, AgentManager still validates locally and retries at most twice.

### CLI invocation isolation

- Claude Code and Codex subprocesses do not inherit proxy variables. They receive only required system variables and the explicitly supplied Base URL/API Key.
- `HOME`, `USERPROFILE`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `TEMP`, and `TMP` point to empty temporary directories.
- The adapters never read `~/.claude`, `~/.codex`, or other agents' global configuration. Allowed tools are derived only from the task `write_scope`.
- Every invocation has a timeout that terminates the process tree. Structured `is_error` values or error events fail the task even when the exit code is 0.
- `validation` commands are disabled by default and run in a constrained cwd only after explicit opt-in.

### Four guarantee layers

| Security layer | Guarantee in this phase |
| --- | --- |
| Prevent an agent from writing out of scope during execution | **Not provided** |
| Detect out-of-scope changes after execution | Guaranteed |
| Prevent unchecked changes from entering the main workspace | Guaranteed |
| Automatically restore the original workspace after a failed check | Not implemented in this phase; requires additional design |

AgentManager does not rely on agent hooks for scope-drift detection. Through independent worktrees, pre/post Git-state audits, and a merge gate, it keeps unverified changes outside the main workspace.

The main workspace remains read-only throughout execution. All agent changes stay in task-specific worktrees; out-of-scope changes are kept or discarded with that worktree. The main workspace is never polluted, so there is no “restore main workspace” step. Failure scenes are preserved with `keep_on_failure`, and users clean up worktrees manually.

### Known limitations

- DNS is resolved by the operating system. Malicious changes to local DNS or hosts files are outside AgentManager's protection.
- DPAPI protects a local secret file for the current Windows user only. It cannot defend against malware that already controls that account.
- Phase 1 supports OpenAI-compatible Chat Completions only. Services that expose only the Responses API are out of scope.
- Token cost depends on provider-reported usage and prices entered by the user. Missing data is explicitly recorded as `unknown`.
- Git auditing can detect changes in the main repository and task worktree, but cannot observe an agent writing directly to other sibling directories or system paths. This phase is not an OS sandbox.
- Patch contents redact known secrets in plain, split, URL-encoded, and base64 forms. Secrets in actual filenames, unknown binary encodings, or encrypted content are outside the guarantee.
- Log lines carry task and stream prefixes to reduce newline-forgery risk; semantic forgery within a single line is not prevented.
- Patches are capped at 10 MiB by default and agent calls time out after 900 seconds by default. Timeout or oversize failures preserve the scene.

### Reporting issues

Report security issues through the repository's GitHub Issues. Do not include API Keys, full requirement text, or raw responses containing credentials.
