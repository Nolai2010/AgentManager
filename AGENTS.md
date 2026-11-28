# AgentManager 开发约定

结构：`src/agentmanager/` 源码，`skills/` 规则，`schemas/` 生成 schema，`tests/` 测试，`eval/` 评测，`official-website/` 官网。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
python -m agentmanager
python -m unittest discover -s tests
python -m agentmanager eval run
pyinstaller --clean AgentManager.spec
```

约定：

- 仅连接配置的 Base URL；禁用重定向与环境代理。
- 不读其他 Agent 配置或凭据；密钥不进入日志、CSV、run。
- Pydantic 是 schema 唯一源，生成文件不手改。
- Skill frontmatter 仅 `name`、`description`，正文按需加载。
- 先写失败测试；不执行任务命令，不启动 Agent CLI。
- 密钥、run、eval 结果、构建产物不提交；提交用中文。
