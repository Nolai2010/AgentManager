# 竞品公开证据审计 / Competitor Public-Evidence Audit

[中文](#zh) · [English](#en)

审计日期 / Audit date: 2026-11-28

本审计只依据指定提交的 README、技术参考和可定位源码。星数、未读版本的实现细节和对话转述不作为证据；无法确认的单元格标为“未核实”。本文不做排名，也不从单个 Hook 的行为推导整个产品的最终安全保证。

This audit uses only READMEs, technical references, and locatable source at the specified commits. Star counts, unread versions, and conversational claims are not evidence. Unconfirmed cells are marked “Unverified”. This is not a ranking and does not infer a product's final guarantees from one hook.

<a id="zh"></a>

## 中文

### 重点项目

| 项目 | 仓库与审计版本 | 修改前拦截 | 执行期隔离 | 修改后审计 | 最终落地门禁 | 规划质量反馈 |
| --- | --- | --- | --- | --- | --- | --- |
| agent-coord / Ribbon Field | [3xC1ibR/agent-coord](https://github.com/3xC1ibR/agent-coord)，commit `cd8fd4c1ef403deb23ac5e1e40bd26fa049ac0f2`；[技术参考](https://github.com/3xC1ibR/agent-coord/blob/cd8fd4c1ef403deb23ac5e1e40bd26fa049ac0f2/docs/reference.md) | 有：结构化写入 scope 冲突检查；文档明确它不是文件系统沙箱 | 有：支持 linked worktree，但不是本审计确认的每任务强制隔离 | 未核实 | 未核实 | 未核实 |
| dibs | 本次审计未取得 dibs 可核实材料，无法确认仓库、版本或证据；共享工作区认领维度的对照结论不成立 | 未核实 | 未核实 | 未核实 | 未核实 | 未核实 |
| Foremerge | [naw103/foremerge](https://github.com/naw103/foremerge)，commit `5e9222a411a0575e59c23e725257ecbccec663da`；[README](https://github.com/naw103/foremerge/blob/5e9222a411a0575e59c23e725257ecbccec663da/README.md) | 有，但为 advisory：语义 scope 冲突警告，不锁文件 | 有：每 Agent 独立 worktree | 有：ChangeSet fingerprint、provenance、validation attempt | 有：validation、冲突和 clean-worktree 门禁生成 accepted ref；随后仍用普通 Git/PR 集成 | 未核实：README 明确尚无公开协同性能结果 |
| agent-semaphore | [alwh1te/agent-semaphore](https://github.com/alwh1te/agent-semaphore)，commit `ba82beb3d876f4313ee9caa192bc8f6b300ad5e5`；[README](https://github.com/alwh1te/agent-semaphore/blob/ba82beb3d876f4313ee9caa192bc8f6b300ad5e5/README.md)、[queue.py](https://github.com/alwh1te/agent-semaphore/blob/ba82beb3d876f4313ee9caa192bc8f6b300ad5e5/src/agent_semaphore/queue.py)、[radar.py](https://github.com/alwh1te/agent-semaphore/blob/ba82beb3d876f4313ee9caa192bc8f6b300ad5e5/src/agent_semaphore/radar.py) | 有：PreToolUse/pre-commit 合作式 admission control | 有：dirty worktree 快照与独立 worktree | 有：`merge-tree --write-tree` 冲突预测与快照证据 | **有：FIFO landing queue、mandatory test gate、fencing、`update-ref` CAS** | 未核实：README 的 benchmark 不等于规划质量反馈闭环 |
| Sigbound | [surya-koritala/sigbound](https://github.com/surya-koritala/sigbound)，commit `81ceb8670e832cb4387125709e1caf24a652d9b8`；[README](https://github.com/surya-koritala/sigbound/blob/81ceb8670e832cb4387125709e1caf24a652d9b8/README.md) | 部分：file lanes 拒绝越界 Agent，但不等同于执行期 OS 禁止 | 有：每 Agent worktree | 有：run ledger 记录命令、结果与落地 SHA | 有：build/test verify、landing policy、敏感路径人工 ack | 未核实 |

agent-semaphore 的 Hook 和 pre-commit 是合作式控制；不能因此抹掉其在最终落地路径上的强制门禁。指定版本源码明确实现 serialized landing queue、mandatory gate、fencing 和 CAS 更新目标 ref。

### 广义竞品

| 项目 | 仓库与审计版本 | 修改前拦截 | 执行期隔离 | 修改后审计 | 最终落地门禁 | 规划质量反馈 |
| --- | --- | --- | --- | --- | --- | --- |
| Parallel Code | [johannesjo/parallel-code](https://github.com/johannesjo/parallel-code)，commit `05ff916423830bca28d13931c4fd4a2e38921236`；[README](https://github.com/johannesjo/parallel-code/blob/05ff916423830bca28d13931c4fd4a2e38921236/README.md) | 未核实 | 有：每任务 branch/worktree | 有：diff 审查与评论 | 人工 merge 或 PR；强制测试门禁未核实 | 未核实 |
| Vibe Kanban | [BloopAI/vibe-kanban](https://github.com/BloopAI/vibe-kanban)，commit `ff914366f91a10bbaf4610a4aad74c58f4beb52c`；[README](https://github.com/BloopAI/vibe-kanban/blob/ff914366f91a10bbaf4610a4aad74c58f4beb52c/README.md) | 未核实 | 有：workspace + branch | 有：diff 审查 | PR 合并；强制本地门禁未核实 | 未核实 |
| Superset（现 Paradev） | 请求路径 `superset-sh/superset` 重定向至 [ParadevAI/Paradev](https://github.com/ParadevAI/Paradev)，commit `b0b0cdc6bd7eadf205a3fe8c45801affefbd89c5`；[README](https://github.com/ParadevAI/Paradev/blob/b0b0cdc6bd7eadf205a3fe8c45801affefbd89c5/README.md) | 未核实 | 有：每任务 worktree/branch | 有：diff、PR checks | PR checks + 人工合并；本地强制门禁未核实 | 未核实 |
| Orca | [stablyai/orca](https://github.com/stablyai/orca)，commit `aa7691f73aa8a758b11a862f4bfc41e8213ff783`；[README](https://github.com/stablyai/orca/blob/aa7691f73aa8a758b11a862f4bfc41e8213ff783/README.md) | 未核实 | 有：worker workspaces/worktrees | 有：review、PR、CI 状态 | README 声称 tested PR；强制门禁实现未核实 | 未核实 |
| Gas Town | [gastownhall/gastown](https://github.com/gastownhall/gastown)，commit `94cc82289d2ead275a62e1db4ef1d4ada4a1f98e`；[README](https://github.com/gastownhall/gastown/blob/94cc82289d2ead275a62e1db4ef1d4ada4a1f98e/README.md) | 未核实 | 有：worktree 持久化 | 有：verification gates 与 merge queue 记录 | 有：Refinery merge queue、verification gate、Bors-style queue | 未核实 |
| T3 Code | 未定位到可确认的官方仓库，版本与证据均未核实 | 未核实 | 未核实 | 未核实 | 未核实 | 未核实 |
| Conductor | 未定位到可确认的官方仓库，版本与证据均未核实 | 未核实 | 未核实 | 未核实 | 未核实 | 未核实 |
| Claude Squad | [smtg-ai/claude-squad](https://github.com/smtg-ai/claude-squad)，commit `070eb9387cda2be2e64aa1a32ee81be160c457a1`；[README](https://github.com/smtg-ai/claude-squad/blob/070eb9387cda2be2e64aa1a32ee81be160c457a1/README.md) | 未核实 | 未核实 | 未核实 | 未核实 | 未核实 |
| ComposioHQ Agent Orchestrator | 请求路径重定向至 [OrchestratorInc/agent-orchestrator](https://github.com/OrchestratorInc/agent-orchestrator)，commit `025ae1ed87029b142b207b357d68020c37e98f50`；[README](https://github.com/OrchestratorInc/agent-orchestrator/blob/025ae1ed87029b142b207b357d68020c37e98f50/README.md) | 未核实 | 有：每任务 branch/worktree | 有：CI、review、冲突回传 | PR 审批与 CI；本地强制门禁未核实 | 未核实 |
| ManyAgents | 名称对应多个不相关仓库，未确认目标，版本与证据均未核实 | 未核实 | 未核实 | 未核实 | 未核实 | 未核实 |
| DeepSeek Harness | [deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness)，commit `841f76d3c51966375ebed9b25512ebce4ac02079`；[README](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/README.md) | 未核实 | 未核实 | 未核实 | 未核实 | 未核实 |

### 允许的结论

在本次审计的指定版本和公开材料范围内，尚未确认这些项目实现了与 AgentManager 相同的“规划契约—执行后审计—人工确认—规划质量反馈”完整闭环。本次审计未取得 dibs 可核实材料，共享工作区认领维度的对照结论不成立。

### 未核实清单

- dibs：本次审计未取得可核实材料，共享工作区认领维度结论不成立。
- T3 Code：未定位到可确认的官方仓库。
- Conductor：搜索结果与同名项目不足以确认目标。
- ManyAgents：名称对应多个不相关仓库，未确认目标。
- 各项目中标记为“未核实”的维度：缺少可定位的指定版本证据，不做补写。

<a id="en"></a>

## English

### Focused projects

| Project | Repository and audited revision | Pre-write blocking | Execution isolation | Post-write audit | Final landing gate | Planning-quality feedback |
| --- | --- | --- | --- | --- | --- | --- |
| agent-coord / Ribbon Field | [3xC1ibR/agent-coord](https://github.com/3xC1ibR/agent-coord), commit `cd8fd4c1ef403deb23ac5e1e40bd26fa049ac0f2`; [reference](https://github.com/3xC1ibR/agent-coord/blob/cd8fd4c1ef403deb23ac5e1e40bd26fa049ac0f2/docs/reference.md) | Yes for structured-write scope conflicts; explicitly not a filesystem sandbox | Linked worktrees are supported; mandatory per-task isolation was not confirmed | Unverified | Unverified | Unverified |
| dibs | No verifiable dibs materials were obtained in this audit; repository, revision, and evidence cannot be confirmed, so the shared-workspace-claim comparison conclusion does not hold | Unverified | Unverified | Unverified | Unverified | Unverified |
| Foremerge | [naw103/foremerge](https://github.com/naw103/foremerge), commit `5e9222a411a0575e59c23e725257ecbccec663da`; [README](https://github.com/naw103/foremerge/blob/5e9222a411a0575e59c23e725257ecbccec663da/README.md) | Advisory semantic-scope warnings; no file locks | Yes: one worktree per agent | Yes: ChangeSet fingerprints, provenance, validation attempts | Yes: validation/conflict/clean-worktree gates create an accepted ref; ordinary Git/PR still performs integration | Unverified: README states no published coordinated performance results |
| agent-semaphore | [alwh1te/agent-semaphore](https://github.com/alwh1te/agent-semaphore), commit `ba82beb3d876f4313ee9caa192bc8f6b300ad5e5`; [README](https://github.com/alwh1te/agent-semaphore/blob/ba82beb3d876f4313ee9caa192bc8f6b300ad5e5/README.md), [queue.py](https://github.com/alwh1te/agent-semaphore/blob/ba82beb3d876f4313ee9caa192bc8f6b300ad5e5/src/agent_semaphore/queue.py), [radar.py](https://github.com/alwh1te/agent-semaphore/blob/ba82beb3d876f4313ee9caa192bc8f6b300ad5e5/src/agent_semaphore/radar.py) | Yes: cooperative PreToolUse/pre-commit admission control | Yes: dirty-worktree snapshots and separate worktrees | Yes: `merge-tree --write-tree` prediction and snapshot evidence | **Yes: FIFO landing queue, mandatory test gate, fencing, and `update-ref` CAS** | Unverified: benchmarks are not a planning-quality feedback loop |
| Sigbound | [surya-koritala/sigbound](https://github.com/surya-koritala/sigbound), commit `81ceb8670e832cb4387125709e1caf24a652d9b8`; [README](https://github.com/surya-koritala/sigbound/blob/81ceb8670e832cb4387125709e1caf24a652d9b8/README.md) | Partial: file lanes reject straying agents; not OS-level prevention | Yes: one worktree per agent | Yes: run ledger records commands, outcomes, and landed SHA | Yes: build/test verification, landing policy, human ack for sensitive paths | Unverified |

agent-semaphore's hooks and pre-commit control are cooperative. That does not remove the mandatory gate on its final landing path. The audited source implements a serialized landing queue, mandatory gate, fencing, and CAS ref update.

### Broad competitors

| Project | Repository and audited revision | Pre-write blocking | Execution isolation | Post-write audit | Final landing gate | Planning-quality feedback |
| --- | --- | --- | --- | --- | --- | --- |
| Parallel Code | [johannesjo/parallel-code](https://github.com/johannesjo/parallel-code), commit `05ff916423830bca28d13931c4fd4a2e38921236`; [README](https://github.com/johannesjo/parallel-code/blob/05ff916423830bca28d13931c4fd4a2e38921236/README.md) | Unverified | Yes: branch/worktree per task | Yes: diff review and comments | Human merge or PR; mandatory test gate unverified | Unverified |
| Vibe Kanban | [BloopAI/vibe-kanban](https://github.com/BloopAI/vibe-kanban), commit `ff914366f91a10bbaf4610a4aad74c58f4beb52c`; [README](https://github.com/BloopAI/vibe-kanban/blob/ff914366f91a10bbaf4610a4aad74c58f4beb52c/README.md) | Unverified | Yes: workspace and branch | Yes: diff review | PR merge; mandatory local gate unverified | Unverified |
| Superset (now Paradev) | Requested path `superset-sh/superset` redirects to [ParadevAI/Paradev](https://github.com/ParadevAI/Paradev), commit `b0b0cdc6bd7eadf205a3fe8c45801affefbd89c5`; [README](https://github.com/ParadevAI/Paradev/blob/b0b0cdc6bd7eadf205a3fe8c45801affefbd89c5/README.md) | Unverified | Yes: worktree/branch per task | Yes: diff and PR checks | PR checks plus human merge; mandatory local gate unverified | Unverified |
| Orca | [stablyai/orca](https://github.com/stablyai/orca), commit `aa7691f73aa8a758b11a862f4bfc41e8213ff783`; [README](https://github.com/stablyai/orca/blob/aa7691f73aa8a758b11a862f4bfc41e8213ff783/README.md) | Unverified | Yes: worker workspaces/worktrees | Yes: review, PR, CI state | README claims tested PRs; mandatory-gate implementation unverified | Unverified |
| Gas Town | [gastownhall/gastown](https://github.com/gastownhall/gastown), commit `94cc82289d2ead275a62e1db4ef1d4ada4a1f98e`; [README](https://github.com/gastownhall/gastown/blob/94cc82289d2ead275a62e1db4ef1d4ada4a1f98e/README.md) | Unverified | Yes: worktree-backed persistence | Yes: verification gates and merge-queue records | Yes: Refinery merge queue, verification gate, Bors-style queue | Unverified |
| T3 Code | No identifiable official repository; revision and evidence unverified | Unverified | Unverified | Unverified | Unverified | Unverified |
| Conductor | Search results were insufficient to identify the intended project | Unverified | Unverified | Unverified | Unverified | Unverified |
| Claude Squad | [smtg-ai/claude-squad](https://github.com/smtg-ai/claude-squad), commit `070eb9387cda2be2e64aa1a32ee81be160c457a1`; [README](https://github.com/smtg-ai/claude-squad/blob/070eb9387cda2be2e64aa1a32ee81be160c457a1/README.md) | Unverified | Unverified | Unverified | Unverified | Unverified |
| ComposioHQ Agent Orchestrator | Requested path redirects to [OrchestratorInc/agent-orchestrator](https://github.com/OrchestratorInc/agent-orchestrator), commit `025ae1ed87029b142b207b357d68020c37e98f50`; [README](https://github.com/OrchestratorInc/agent-orchestrator/blob/025ae1ed87029b142b207b357d68020c37e98f50/README.md) | Unverified | Yes: branch/worktree per task | Yes: CI, review, conflict feedback | PR approval and CI; mandatory local gate unverified | Unverified |
| ManyAgents | The name maps to several unrelated repositories; target unconfirmed | Unverified | Unverified | Unverified | Unverified | Unverified |
| DeepSeek Harness | [deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness), commit `841f76d3c51966375ebed9b25512ebce4ac02079`; [README](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/README.md) | Unverified | Unverified | Unverified | Unverified | Unverified |

### Permitted conclusion

Within the specified revisions and public materials audited here, we have not confirmed that these projects implement the same complete “planning contract — post-execution audit — human confirmation — planning-quality feedback” loop as AgentManager. No verifiable dibs materials were obtained in this audit, so the shared-workspace-claim comparison conclusion does not hold.

### Unverified list

- dibs: no verifiable materials were obtained; the shared-workspace-claim comparison conclusion does not hold.
- T3 Code: no identifiable official repository.
- Conductor: search results were insufficient to identify the intended project.
- ManyAgents: the name maps to several unrelated repositories.
- Any cell marked “Unverified”: no locatable evidence at the specified revision; no details were filled in.
