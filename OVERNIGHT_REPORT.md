# AgentManager 无人值守过夜报告

时间范围：2026-11-28 夜 → 2026-11-29 09:00（Asia/Shanghai）  
起始基线：`4f02e67`，main 与 origin 一致，工作树干净，158 项测试通过。  
实际收尾：2026-11-29 01:10 左右，提前完成队列，未制造低价值改动。

## 包完成记录

| 包名 | 起止时间 | 改动文件 | 测试结果 | 证据路径 | 遗留问题 |
| --- | --- | --- | --- | --- | --- |
| P0 安全边界对抗性加固 | 00:25–00:33 | `tests/test_security_adversarial.py`、`models.py`、`worktree.py`、`provider.py`、`scheduler.py`、`SECURITY.md` | 167 项通过，schema 通过 | `docs/evidence/overnight/p0-unittest.txt`、`tests/test_security_adversarial.py` | 兄弟目录直写、实际文件名密钥、未知二进制/加密内容仍为已知限制 |
| P1 适配器离线契约核对 | 00:33–00:39 | `claude_code.py`、`codex.py`、`docs/development/adapter-contracts.md`、fixture、测试、索引 | 176 项通过，schema 通过 | `docs/evidence/overnight/p1-unittest.txt`、`docs/development/adapter-contracts.md` | Claude Code 2.1.332 help 未列出 `--max-turns`，保留原参数并标为冲突 |
| P2 Eval 基准扩容与聚合 | 00:39–00:46 | `eval/cases/v2.json`、`eval.py`、`cli.py`、README、测试 | 179 项通过，schema 通过 | `docs/evidence/overnight/p2-unittest.txt`、`eval/cases/v2.json` | 小样本不下统计显著性结论；Fake 不计 `execution_pass` |
| P3 开源冷启动工程化 | 00:46–00:53 | Windows CI、issue/PR 模板、`CONTRIBUTING.md`、`scripts/reproducible_build.py`、README、索引、测试 | 182 项通过，schema 通过 | `docs/evidence/overnight/p3-unittest.txt`、`.github/workflows/windows.yml` | 初版 CI 暴露 Windows 8.3 短路径与 cp1252 编码问题，已在 P5 修复 |
| P4 官网验证欠账 | 00:53–00:58 | `official-website/index.html`、`tests/test_website_accessibility.py` | 185 项通过，schema 通过 | `docs/evidence/overnight/p4-unittest.txt`、`docs/evidence/overnight/website-dom.txt` | `VISUAL_SURFACE_UNAVAILABLE`：无本机无头浏览器，只有 DOM/静态检查 |
| P5 收尾报告与最终验证 | 00:58–01:10 | 本报告、`docs/evidence/overnight/*`、CI 短路径与编码修复 | 185 项通过，schema 通过，Windows CI 全绿，构建冒烟通过 | `docs/evidence/overnight/unittest.txt`、`schema-check.txt`、`build.txt`、`package-smoke.txt`、`windows-ci.json` | 见“需要用户决定的事项” |

## P0 发现清单

### 已修

- Windows 反斜杠、正斜杠、`../`、绝对路径、盘符、UNC、空 glob 继续拒绝。
- 拒绝尾部空格/点，避免 Windows 路径规范化绕过。
- Windows glob 匹配改为大小写不敏感。
- junction/symlink 指向 worktree 外时判定 scope violation。
- Agent 直接修改主仓库时，通过执行前后主仓库快照比对判失败。
- `git apply --check` 对含 `../` 的 crafted patch 实测返回非零，未越界落盘。
- 密钥原文、分片、URL 编码、base64 形式进入日志、patch、raw、CSV、异常文本时脱敏。
- 日志每行添加任务与流前缀，降低换行伪造风险。
- patch 默认上限 10 MiB；Agent 默认超时 900 秒。
- CSV 公式注入转义已有回归覆盖。

### 已知限制

- Git 审计不能观察 Agent 直接写入其他兄弟目录或系统路径；本阶段不是 OS 沙箱。
- patch 正文脱敏不覆盖实际文件名、未知二进制编码或加密内容。
- 日志前缀不能防止单行内的语义伪造。
- 已知限制已写入 `SECURITY.md`，四层保证表未修改。

## P1 约束冲突

本机 Claude Code `2.1.332` 的 `claude --help` 未列出 `--max-turns`，但原第二阶段方案明确要求该参数。当前未自行删除或替换，已在 `docs/development/adapter-contracts.md` 标为“冲突，待真机验证”。Codex CLI `0.172.0` 的 `codex exec --help` 已核对 `--json`、`--sandbox workspace-write`、`--skip-git-repo-check`、`-o`。

## P2 说明

- 新增 `eval/cases/v2.json`，32 条 fake 用例，`rubric_version=2.0`。
- 第一条 v1 用例集语义未改。
- `eval compare` 支持多个 `--run`，输出越界率、冲突率、四态分布、人工分钟均值/中位数。
- 明确输出“小样本不下统计显著性结论”。
- Fake 的 `execution_pass` 固定为 false。

## P3 CI 修复记录

Windows CI 初次运行发现两处问题：

1. `tempfile` 在 GitHub runner 返回 8.3 短路径，测试直接比较 `Path` 字符串失败；改为 `os.path.samefile`。
2. PowerShell 默认 cp1252，中文 schema 输出触发 `UnicodeEncodeError`；工作流固定 `PYTHONIOENCODING=utf-8`。

最终 Windows CI：`46168490000`，测试、schema、构建、冒烟全部成功。

## P4 官网证据

- 375px：`scrollWidth=360`，无横向溢出，菜单与语言按钮显示。
- 768px：`scrollWidth=753`，无横向溢出。
- 1440px：`scrollWidth=1425`，无横向溢出。
- 打印 CSS 存在；图片 alt、按钮名称、导航标签、标题结构、焦点样式和关键颜色对比度测试通过。
- 本机未安装 Edge/Chrome/Chromium，也没有 Playwright/Puppeteer；内置浏览器表面隐藏，无法截图。状态记为 `VISUAL_SURFACE_UNAVAILABLE`，未伪造截图。

## 最终验证命令与结果

```powershell
python -m unittest discover -s tests -v
```

结果：`Ran 185 tests in 79.028s`，`OK`，`exit_code=0`。完整输出：`docs/evidence/overnight/unittest.txt`。

```powershell
python -m agentmanager schema check
```

结果：`schema 与 Pydantic 模型一致`，`exit_code=0`。完整输出：`docs/evidence/overnight/schema-check.txt`。

```powershell
python scripts/reproducible_build.py
```

结果：`Build complete`，`locked_packages=19`，生成 `dist/SHA256SUMS.txt`，`exit_code=0`。完整输出：`docs/evidence/overnight/build.txt`。

```powershell
dist/AgentManager/AgentManager.exe schema check
```

结果：`schema 与 Pydantic 模型一致`，`exit_code=0`。完整输出：`docs/evidence/overnight/package-smoke.txt`。

## 需要用户决定的事项

1. 是否在用户真机上启用真实 Claude Code / Codex CLI 验证，并确认 `--max-turns` 应保留、替换还是删除。
2. 是否把“兄弟目录直写不可观察、文件名密钥不脱敏、未知二进制编码不保证”这三条已知限制同步进对外 README。
3. 是否继续追查 dibs；当前保持“未取得可核实材料，共享工作区认领维度结论不成立”。
4. 是否接受当前官网只有 DOM/静态无障碍证据，或后续安装本机无头浏览器补视觉截图。

## 真实性声明

- 真实 Claude Code / Codex / Qoder CLI 本轮未验证。
- 未调用真实模型 API，未使用真实 API Key，未产生付费请求。
- Fake 结果不计入真实通过，不计 `execution_pass`。
- 竞品未核实项保持原状，没有任何“未核实”被改成“已核实”。

## 最终提交

代码、CI 修复与首批证据提交：`e2f5da5`。  
报告与完整证据提交：`d4094aa`。  
本行由后续文档补充提交写入；最终提交 hash 以 `git rev-parse origin/main` 为准。
