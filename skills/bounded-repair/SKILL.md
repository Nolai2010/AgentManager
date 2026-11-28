---
name: bounded-repair
description: 根据具体校验错误修复结构化输出且不扩大任务范围 / Repair structured output from concrete validation errors without expanding scope。仅在首次规划未通过且错误可操作时加载 / Load only after the first planning failure when errors are actionable。
---

# 有界修复 / Bounded Repair

## 中文

- 只修复错误文本指出的字段、数量、引用或依赖问题。
- 保留已经明确的需求决定，不借修复机会新增功能或改变业务规则。
- 每轮都把完整错误路径和原因作为反馈，不只说“格式错误”。
- 首次失败后最多再请求两次；第三次仍失败就停止并保留原始返回。
- 缺少业务信息时返回澄清问题，不编造答案。
- 不通过删除任务、放宽验收条件或添加未定义字段来迎合校验器。

## English

- Fix only the fields, counts, references, or dependencies named in the error text.
- Preserve established requirement decisions; never add features or change business rules during repair.
- Feed back complete error paths and reasons every round instead of saying only “invalid format”.
- Make at most two more requests after the first failure; stop on the third failure and preserve raw responses.
- Return clarification questions when business information is missing; never invent answers.
- Never delete tasks, weaken acceptance criteria, or add undefined fields to satisfy the validator.
