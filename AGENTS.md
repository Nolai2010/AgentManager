# AgentManager 开发约定 / AgentManager Development Guide

[中文](#zh) · [English](#en)

<a id="zh"></a>

## 中文

目标：把软件需求转成可验收规格与 3–8 个原子任务，并通过隔离执行、证据审计和人工验收形成质量反馈闭环。

结构：`src/agentmanager/` 源码，`skills/` 规则，`schemas/` 生成 schema，`tests/` 测试，`eval/` 评测，`official-website/` 双语官网。

### 命令 / Commands

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
python -m agentmanager
python -m unittest discover -s tests
python -m agentmanager eval run
python -m agentmanager run --spec runs/<id>/spec.json --repo . --adapter fake
python -m agentmanager worktree list --repo .
python -m agentmanager worktree clean --all --repo .
python -m agentmanager patch show --run <id> --task T01
python -m agentmanager merge --run <id> --repo .
python -m agentmanager eval compare --run <id-a> --run <id-b>
python -m agentmanager export --run <id> --task T01 --out task-export
pyinstaller --clean AgentManager.spec
```

### 约定 / Conventions

| 中文 | English |
| --- | --- |
| 仅连接配置的 Base URL；禁用重定向与环境代理。 | Connect only to the configured Base URL; disable redirects and environment proxies. |
| 不读其他 Agent 配置或凭据；密钥不进入日志、CSV、run。 | Do not read other agents' configuration or credentials; keep secrets out of logs, CSV files, and runs. |
| Pydantic 是 schema 唯一源，生成文件不手改。 | Pydantic is the only schema source; never edit generated files by hand. |
| Skill frontmatter 仅 `name`、`description`，正文按需加载。 | Skill frontmatter contains only `name` and `description`; load bodies on demand. |
| 先写失败测试；不执行任务命令，不启动 Agent CLI。 | Write failing tests first; never execute task commands or start an agent CLI. |
| 密钥、run、eval 结果、构建产物不提交；提交用中文。 | Never commit secrets, runs, eval results, or build artifacts; use Chinese commit messages. |

<a id="en"></a>

## English

Goal: turn software requirements into acceptance-ready specifications and 3–8 atomic tasks, then close the quality loop through isolated execution, evidence audits, and human acceptance.

Structure: `src/agentmanager/` source code, `skills/` rules, `schemas/` generated schemas, `tests/` tests, `eval/` evaluations, and `official-website/` the bilingual website.

### Commands

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
python -m agentmanager
python -m unittest discover -s tests
python -m agentmanager eval run
python -m agentmanager run --spec runs/<id>/spec.json --repo . --adapter fake
python -m agentmanager worktree list --repo .
python -m agentmanager worktree clean --all --repo .
python -m agentmanager patch show --run <id> --task T01
python -m agentmanager merge --run <id> --repo .
python -m agentmanager eval compare --run <id-a> --run <id-b>
python -m agentmanager export --run <id> --task T01 --out task-export
pyinstaller --clean AgentManager.spec
```

### Conventions

| English | 中文 |
| --- | --- |
| Connect only to the configured Base URL; disable redirects and environment proxies. | 仅连接配置的 Base URL；禁用重定向与环境代理。 |
| Do not read other agents' configuration or credentials; keep secrets out of logs, CSV files, and runs. | 不读其他 Agent 配置或凭据；密钥不进入日志、CSV、run。 |
| Pydantic is the only schema source; never edit generated files by hand. | Pydantic 是 schema 唯一源，生成文件不手改。 |
| Skill frontmatter contains only `name` and `description`; load bodies on demand. | Skill frontmatter 仅 `name`、`description`，正文按需加载。 |
| Write failing tests first; never execute task commands or start an agent CLI. | 先写失败测试；不执行任务命令，不启动 Agent CLI。 |
| Never commit secrets, runs, eval results, or build artifacts; use Chinese commit messages. | 密钥、run、eval 结果、构建产物不提交；提交用中文。 |
