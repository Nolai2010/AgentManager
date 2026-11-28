from .base import AgentAdapter, AgentAdapterConfig, AgentRunResult
from .claude_code import ClaudeCodeAdapter
from .codex import CodexAdapter
from .fake import FakeAdapter
from .qoder import QoderAdapter


def get_adapter(name: str, config: AgentAdapterConfig | None = None) -> AgentAdapter:
    adapters = {
        "claude": ClaudeCodeAdapter,
        "codex": CodexAdapter,
        "qoder": QoderAdapter,
        "fake": FakeAdapter,
    }
    try:
        adapter = adapters[name]
    except KeyError as error:
        raise ValueError(f"未知 Agent 适配器：{name}") from error
    return adapter(config=config) if adapter is not FakeAdapter else adapter()


__all__ = ["AgentAdapter", "AgentAdapterConfig", "AgentRunResult", "get_adapter"]
