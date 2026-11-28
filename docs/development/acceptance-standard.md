# AgentManager 第一阶段验收标准 / AgentManager Phase 1 Acceptance Standard

[中文](#zh) · [English](#en)

<a id="zh"></a>

## 中文

本文件只定义“什么算通过”，不替代实现或测试。

### 总口径

六项成功标准全部有可复跑证据才完成。自动化测试不能替代真实模型验证；缺少真实服务时，只能报告本地假服务证据，不得声称真实模型通过。

### AC-01：配置与能力探测

- 能配置 Base URL、API Key 和模型名。
- 探测结果分为严格 schema、普通 schema、校验器重试三档并在 UI 显示。
- 认证、限流、网络错误不降级为“不支持”。
- 重定向、环境代理和其他 origin 请求被拒绝。

### AC-02：规格与任务契约

- 正常需求生成 3–8 个任务。
- 每个任务有 goal、3–7 条验收条件、相对 glob 写入范围、依赖、停止规则和验证命令。
- 模糊需求输出 1–3 个最小澄清问题且不生成任务。
- 冲突需求明确指出冲突，不擅自选择业务规则。

### AC-03：硬约束与重试

- 所有模型 `extra="forbid"`，枚举使用 `Literal`。
- 传输 schema 从 Pydantic 生成，并有防漂移测试。
- 校验错误回灌给模型；首次失败后最多再尝试两次。
- 首次校验失败率进入 run 与 eval 记录。

### AC-04：版本化 Skill

- 每个 SKILL.md 的 frontmatter 只有 name 和 description。
- name 为小写连字符且与目录一致；description 为两句话。
- 默认只读取元数据，正文仅在规划、校验说明或有界修复时加载。

### AC-05：本地恢复

- spec、任务、校验、脱敏原始返回和运行状态落到本地文件。
- 文件为人可编辑文本，可 diff、可重新打开并再次校验。
- 写入采用临时文件替换，API Key 不进入 run。

### AC-06：Eval 与界面

- 8 个脱敏用例覆盖带测试 bug、小功能、模糊需求、冲突输入及四个补充场景。
- CSV 记录首次通过率、人工修改分钟数、无关字段率、token 成本和 revision。
- UI 能展示 spec、任务、校验结果、原始返回与 eval 结果。
- 每条真实需求保留“输入 → spec → 任务 → 校验通过”证据。

### 非目标

不启动 Agent CLI，不执行任务命令，不做 worktree、文件隔离、合并、插件市场、手机端、云同步、遥测或自动更新。

<a id="en"></a>

## English

This document defines what counts as a pass. It does not replace implementation or tests.

### Overall standard

Phase 1 is complete only when all six success criteria have reproducible evidence. Automated tests do not replace real-model validation. Without a real service, report local fake-service evidence only and never claim that a real model passed.

### AC-01: Configuration and capability probing

- Base URL, API Key, and model name are configurable.
- The UI shows one of three probing results: strict schema, plain schema, or validator retry.
- Authentication, rate-limit, and network errors are not downgraded to “unsupported”.
- Redirects, environment proxies, and requests to other origins are rejected.

### AC-02: Specification and task contracts

- A normal requirement produces 3–8 tasks.
- Every task includes a goal, 3–7 acceptance criteria, a relative glob write scope, dependencies, stop rules, and validation commands.
- An ambiguous requirement produces 1–3 minimal clarification questions and no tasks.
- Conflicting requirements identify the conflict without silently choosing a business rule.

### AC-03: Hard constraints and retries

- Every model uses `extra="forbid"`, and enums use `Literal`.
- Transport schemas are generated from Pydantic and protected against drift by tests.
- Validation errors are fed back to the model; after the first failure, at most two more attempts are allowed.
- First-attempt validation failure rate is recorded in runs and eval results.

### AC-04: Versioned Skills

- Every SKILL.md frontmatter contains only name and description.
- The name uses lowercase hyphens, matches its directory, and the description contains exactly two sentences.
- Metadata is loaded by default; the body is loaded only for planning, validation guidance, or bounded repair.

### AC-05: Local recovery

- Specifications, tasks, validation, redacted raw responses, and run state are written to local files.
- Files are human-editable text that can be diffed, reopened, and validated again.
- Writes use temporary-file replacement, and API Keys never enter a run.

### AC-06: Eval and interface

- Eight desensitized cases cover a bug with a test, a small feature, an ambiguous requirement, conflicting input, and four additional scenarios.
- CSV records first-pass rate, manual editing minutes, unrelated-field rate, token cost, and revision.
- The UI displays specifications, tasks, validation results, raw responses, and eval results.
- Every real requirement retains evidence for “input → spec → tasks → validation passed”.

### Non-goals

No agent CLI execution, task-command execution, worktrees, file isolation, merging, plugin marketplace, mobile clients, cloud sync, telemetry, or automatic updates.
