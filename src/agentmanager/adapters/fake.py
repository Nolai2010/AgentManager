from collections.abc import Callable
from pathlib import Path

from ..models import TaskContract
from .base import AgentAdapter, AgentAdapterConfig, AgentRunResult


class FakeAdapter(AgentAdapter):
    def __init__(self, script: Callable[[TaskContract, Path], AgentRunResult] | None = None):
        self.script = script

    def run(self, task_contract: TaskContract, worktree_path: Path, timeout: int) -> AgentRunResult:
        if self.script is not None:
            return self.script(task_contract, worktree_path)
        return AgentRunResult(
            exit_code=0,
            stdout="fake adapter success",
            stderr="",
            structured_output={"task_id": task_contract.id, "fake": True},
            duration_ms=0,
        )
