# Agent 适配器离线契约 / Agent Adapter Offline Contracts

[中文](#zh) · [English](#en)

核对日期 / Checked: 2026-11-29

本文件只依据本机 `--help`、`--version` 和仓库内脱敏 fixture。未调用真实模型、未读取 API Key、未运行 Agent 任务。

This document uses only local `--help`, `--version`, and desensitized repository fixtures. No real model, API Key, or agent task was used.

<a id="zh"></a>

## 中文

### 本机版本

- Claude Code：`2.1.332`
- Codex CLI：`0.172.0`

### Claude Code

| 字段 / 参数 | 依据 | 状态 | 风险 |
| --- | --- | --- | --- |
| `-p` | `claude --help` 明确为非交互 print | 已核对 | 无 |
| `--output-format json` | help 支持 `json` 单结果 | 已核对 | 实际 JSON 字段仍可能随版本变化 |
| `--allowedTools` | help 支持逗号或空格分隔工具名 | 已核对 | glob 权限规则的真实匹配语义待真机验证 |
| `--permission-mode dontAsk` | help 枚举包含 `dontAsk` | 已核对 | 不代表 OS 沙箱 |
| `--bare` | help 说明跳过 hooks、keychain、CLAUDE.md 自动发现，Auth 仅 API key/helper | 已核对 | 与隔离环境组合仍需真机冒烟 |
| `--max-turns N` | 原方案要求；本机 help 未列出 | **冲突，待真机验证** | 当前参数可能被 CLI 拒绝 |
| `subtype` / `is_error` / `result` | 仓库 fixture 与既有解析逻辑 | 已核对 fixture | 未取得官方 JSON schema |
| 未知 `subtype` | 新增 fixture `claude_unknown_subtype.json` | 已核对：拒绝 | 未来新增成功 subtype 需要更新适配器 |

### Codex

| 字段 / 参数 | 依据 | 状态 | 风险 |
| --- | --- | --- | --- |
| `codex exec` | `codex exec --help` | 已核对 | 无 |
| `--json` | help 说明 stdout 输出 JSONL | 已核对 | 事件字段不是稳定公共 schema |
| `--sandbox workspace-write` | help 枚举包含该值 | 已核对 | worktree 外写行为仍受 OS 权限影响 |
| `--skip-git-repo-check` | help 明确 | 已核对 | 本适配器仍在 git worktree 内运行 |
| `-o <file>` | help 别名 `--output-last-message` | 已核对 | 文件内容格式待真机验证 |
| `item.completed` / `agent_message` / `turn.completed` | 仓库 JSONL fixture | 已核对 fixture | 未取得官方事件 schema |
| 截断 JSONL | 新增 fixture `codex_truncated.jsonl` | 已核对：拒绝 | 非 JSON 诊断行也会失败，符合 `--json` 契约 |

### 隔离环境

`HOME`、`USERPROFILE`、`CLAUDE_CONFIG_DIR`、`CODEX_HOME`、`TEMP`、`TMP` 指向临时空目录；仅继承系统运行变量与显式 Base URL/API Key。该行为有单元测试，但未做真实 CLI 认证冒烟。

### Qoder

保持 `NotImplementedError`，等待官方非交互 CLI 契约。

<a id="en"></a>

## English

### Local versions

- Claude Code: `2.1.332`
- Codex CLI: `0.172.0`

### Claude Code

| Field / flag | Evidence | Status | Risk |
| --- | --- | --- | --- |
| `-p` | `claude --help` identifies non-interactive print mode | Verified | None |
| `--output-format json` | Help supports single-result `json` | Verified | Actual JSON fields may change by version |
| `--allowedTools` | Help accepts comma- or space-separated tools | Verified | Real glob permission semantics need a live check |
| `--permission-mode dontAsk` | Help enum includes `dontAsk` | Verified | Not an OS sandbox |
| `--bare` | Help says it skips hooks, keychain, and CLAUDE.md discovery; auth uses API key/helper only | Verified | Combined behavior with the isolated environment still needs a live smoke test |
| `--max-turns N` | Required by the original plan; absent from local help | **Conflict, pending live verification** | The current flag may be rejected |
| `subtype` / `is_error` / `result` | Repository fixtures and existing parser | Fixture verified | No official JSON schema obtained |
| Unknown `subtype` | New `claude_unknown_subtype.json` fixture | Verified: rejected | New success subtypes require adapter updates |

### Codex

| Field / flag | Evidence | Status | Risk |
| --- | --- | --- | --- |
| `codex exec` | `codex exec --help` | Verified | None |
| `--json` | Help specifies JSONL on stdout | Verified | Event fields are not a stable public schema |
| `--sandbox workspace-write` | Help enum includes the value | Verified | Writes outside the worktree still depend on OS permissions |
| `--skip-git-repo-check` | Explicit in help | Verified | The adapter still runs inside a git worktree |
| `-o <file>` | Help alias for `--output-last-message` | Verified | File format needs live verification |
| `item.completed` / `agent_message` / `turn.completed` | Repository JSONL fixtures | Fixture verified | No official event schema obtained |
| Truncated JSONL | New `codex_truncated.jsonl` fixture | Verified: rejected | Non-JSON diagnostic lines also fail, matching the `--json` contract |

### Isolated environment

`HOME`, `USERPROFILE`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `TEMP`, and `TMP` point to empty temporary directories. Only required system variables and explicit Base URL/API Key values are inherited. Unit tests cover this behavior, but no real CLI authentication smoke test was run.

### Qoder

Remains `NotImplementedError` pending an official non-interactive CLI contract.
