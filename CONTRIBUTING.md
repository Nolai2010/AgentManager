# 贡献指南 / Contributing

[中文](#zh) · [English](#en)

<a id="zh"></a>

## 中文

1. 先阅读 `AGENTS.md` 与 `SECURITY.md`。
2. 新功能或 bug 修复先写失败测试，再实现。
3. 不读取其他 Agent 的配置或凭据，不调用真实模型或付费 API。
4. 不提交 `runs/`、`dist/`、`build/`、密钥或本地设置。
5. 提交前运行：

```powershell
python -m unittest discover -s tests -v
python -m agentmanager schema check
```

6. 提交信息使用中文，说明改动原因。
7. 涉及安全边界时，同时更新 `SECURITY.md` 的已知限制与对抗测试。

<a id="en"></a>

## English

1. Read `AGENTS.md` and `SECURITY.md` first.
2. Write a failing test before implementing a feature or bug fix.
3. Never read other agents' configuration or credentials, and never call real models or paid APIs.
4. Do not commit `runs/`, `dist/`, `build/`, secrets, or local settings.
5. Run before committing:

```powershell
python -m unittest discover -s tests -v
python -m agentmanager schema check
```

6. Use Chinese commit messages and explain why the change is needed.
7. Security-boundary changes must update `SECURITY.md` limitations and adversarial tests.
