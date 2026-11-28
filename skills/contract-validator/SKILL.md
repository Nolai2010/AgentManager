---
name: contract-validator
description: 解释规格与任务契约的校验规则和通过标准 / Explain validation rules and pass criteria for specs and task contracts。用户要查看失败原因、人工修订产物或调整评测口径时使用 / Use when reviewing failures, editing artifacts, or updating eval criteria。
---

# 契约校验 / Contract Validation

## 中文

### 两层校验

1. **schema 校验**：字段、类型、Literal 枚举、额外字段和数量边界由 Pydantic 强制。
2. **语义校验**：状态与任务数量、问题闸门、需求覆盖、依赖存在且无环、相对 glob、模糊验收条件和重复目标。

任一层失败都不算通过。不能通过删字段、降低任务数或放宽 schema 让结果变绿。

### 人工复核

代码不能证明验收条件真的覆盖业务语义。人工复核至少检查：

- 验收条件能否观察或执行验证。
- 任务范围是否小于原需求且没有遗漏。
- 澄清问题是否最少且确实阻断实现。
- 验证命令是否与验收条件对应。

### Eval 失败处理

先定位失败来自规则、参考样例还是校验器，再修改对应事实源并增加回归测试。只追加“下次注意”不算修复。

## English

### Two validation layers

1. **Schema validation:** Pydantic enforces fields, types, `Literal` enums, forbidden extra fields, and size boundaries.
2. **Semantic validation:** checks status and task counts, clarification gates, requirement coverage, existing acyclic dependencies, relative globs, vague acceptance criteria, and duplicate goals.

A failure in either layer is not a pass. Never turn a failing result green by deleting fields, reducing task counts, or weakening the schema.

### Human review

Code cannot prove that acceptance criteria cover the intended business semantics. Human review must check at least:

- Whether each criterion can be observed or verified by execution.
- Whether task scopes are smaller than the requirement and leave no gaps.
- Whether clarification questions are minimal and truly block implementation.
- Whether validation commands correspond to acceptance criteria.

### Handling eval failures

First determine whether a failure comes from rules, reference examples, or the validator. Then change the relevant source of truth and add a regression test. Adding “be more careful next time” alone is not a fix.
