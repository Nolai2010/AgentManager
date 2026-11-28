# AgentManager（智能体协调器）

AgentManager 是一个本机桌面程序：你输入一句软件需求，它调用你自己配置的大模型服务，把需求整理成一份规格和 3–8 个可以逐项验收的任务契约。

它目前只负责“把需求规划清楚”，不会替你启动其他 Agent、修改代码或执行命令。

## 它能做什么

- 配置 Base URL、API Key 和模型名，并探测模型服务对结构化输出的支持程度。
- 输出规格、原子任务、验收条件、允许修改的 glob 范围、依赖关系、停止规则和验证命令。
- 用代码定义的 schema 检查每次返回；不支持严格结构化输出时，自动改为校验并最多重试两次。
- 需求缺少业务规则或状态流转信息时，输出最少待澄清问题，不替你做决定。
- 把规格、任务、校验结果和脱敏原始返回保存到本地，方便编辑、对比和跨会话继续。
- 提供 8 个脱敏 eval 用例，记录首次通过率、人工修改分钟数、无关字段率和 token 成本。

## 运行环境

- Windows 10/11，Python 3.11–3.14。
- 一个兼容 OpenAI Chat Completions 接口的模型服务。
- 不需要 Node.js、.NET、数据库或账号。

## 安装与启动

在仓库根目录打开 PowerShell：

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
python -m agentmanager
```

启动后填写：

1. Base URL，例如服务商提供的 API 根地址。
2. API Key。
3. 模型名。

API Key 默认只保留在当前程序内存中。只有勾选“记住密钥”后，才会用 Windows DPAPI 加密保存到本机自己的设置目录。

## 输出是什么意思

一次规划会生成一个本地 run，包含：

- `request.md`：你输入的原始需求。
- `spec.md`：目标、需求清单、非目标和假设。
- `tasks.md`：任务契约，包含验收条件、写入范围、依赖、停止规则和验证命令。
- `result.json`：结构化结果。
- `validation.json`：schema 与语义校验结果。
- `raw.json`：经过密钥脱敏的模型原始返回。
- `run.json`：模型、能力档位、尝试次数和 token 使用量。

任务中的 `validation` 命令只是给后续执行者看的契约。第一阶段不会执行这些命令。

## 结构化输出档位

界面会明确显示当前档位：

- `STRICT_SCHEMA`：服务接受严格 JSON Schema，输出仍由 Pydantic 复核。
- `JSON_SCHEMA`：服务接受 JSON Schema，校验失败时最多重试两次。
- `VALIDATOR_RETRY`：服务不支持结构化格式，由代码提供 schema 并硬校验，失败时最多重试两次。

认证失败、限流和网络错误会直接显示，不会被误判为“不支持”。

## 测试

```powershell
python -m unittest discover -s tests -v
python -m agentmanager schema check
```

测试包含本地假模型服务，用来验证严格模式、降级、错误回灌、重试上限、出站白名单和密钥脱敏。

## 运行 eval

先在界面中保存模型配置，再运行：

```powershell
python -m agentmanager eval run --suite eval/cases/v1.json --out eval/results/v1
```

结果写入 CSV 和每个用例的 run 目录。首次通过率由本地规则计算；人工修改分钟数需要评审人填写。模型服务没有返回 token 用量时，成本会明确记录为 `unknown`，不会伪造为零。

## Windows 打包

```powershell
pyinstaller --noconfirm --clean AgentManager.spec
```

可运行文件位于 `dist/AgentManager/AgentManager.exe`。这是便携目录包，不包含自动更新或安装服务。

## 安全与隐私

- 只连接你配置的 Base URL，禁用重定向和环境代理。
- 不读取其他 AI Agent 的配置或凭据。
- 无遥测、账号、云同步、数据库和自动更新。
- API Key 不进入日志、CSV 或本地规划结果。

详细边界见 [SECURITY.md](SECURITY.md)。

## 文档布局

- [AGENTS.md](AGENTS.md)：开发命令和仓库约定。
- [docs/index.md](docs/index.md)：文档索引。
- `docs/development/acceptance-standard.md`：第一阶段验收口径。
- `official-website/index.html`：用于 GitHub Pages 的单页静态官网。

## 后续路线

第二阶段才考虑：启动 Agent CLI、git worktree 与文件隔离、任务执行后的合并、插件市场和手机端。当前版本没有这些功能，也没有全局 YOLO 开关。
