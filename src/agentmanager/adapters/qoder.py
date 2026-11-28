from pathlib import Path

from ..models import TaskContract
from .base import AgentAdapter, AgentAdapterConfig, AgentRunResult


class QoderAdapter(AgentAdapter):
    def __init__(self, config: AgentAdapterConfig | None = None):
        self.config = config

    def run(self, task_contract: TaskContract, worktree_path: Path, timeout: int) -> AgentRunResult:
        # TODO: Implement after the official non-interactive CLI contract is confirmed.
        raise NotImplementedError("Qoder 非交互 CLI 适配器尚未实现")
