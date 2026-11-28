---
name: requirement-to-contract
description: 把一条软件需求转成可验收规格与原子任务契约 / Turn a requirement into an acceptance-ready spec and atomic tasks。用户要开始新需求规划或恢复未完成规划时使用 / Use when starting or resuming requirement planning。
---

# 需求转任务契约 / Requirement to Task Contract

## 中文

### 决策闸门

- 业务规则、状态流转或优先级缺失且会影响实现时，输出 `needs_clarification`。
- 只问 1–3 个会改变实现方向的最小问题，不替用户猜决策。
- 输入互相冲突时，列出冲突双方并要求确认，不静默选择其一。
- 信息足够时输出 `ready`，任务数严格保持在 3–8 个。

### 任务拆解

- 每个任务只承担一个可独立验收的结果。
- 每个任务必须引用至少一个需求编号，所有需求都要被覆盖。
- 每个任务写 3–7 条可判定验收条件，禁止“合理”“适当”“待定”等模糊表述。
- `write_scope` 只写相对 glob，不写绝对路径或 `..`。
- `depends_on` 只能引用存在的任务，不能成环。
- `stop_rules` 写明越界、失败或信息缺失时何时停止。
- `validation` 写具体命令、相对工作目录和期望退出码 0；本阶段不执行命令。

### 输出

只使用代码随请求提供的 schema，不增加字段。`ready` 不携带澄清问题；`needs_clarification` 不生成任务。

## English

### Decision gate

- Return `needs_clarification` when missing business rules, state transitions, or priorities would change the implementation.
- Ask only 1–3 minimal questions that affect implementation direction; never guess on the user's behalf.
- When inputs conflict, identify both sides and request confirmation instead of silently choosing one.
- Return `ready` with exactly 3–8 tasks when enough information is available.

### Task decomposition

- Give each task one independently verifiable outcome.
- Reference at least one requirement ID from every task and cover every requirement.
- Write 3–7 decidable acceptance criteria per task. Reject vague wording such as “reasonable”, “appropriate”, or “to be decided”.
- Use relative globs in `write_scope`; never use absolute paths or `..`.
- `depends_on` may reference only existing tasks and must not contain cycles.
- State in `stop_rules` when to stop due to scope violations, failures, or missing information.
- Put a concrete command, relative working directory, and expected exit code 0 in `validation`; do not execute commands in this phase.

### Output

Use only the schema supplied with the request and add no fields. `ready` contains no clarification questions; `needs_clarification` contains no tasks.
