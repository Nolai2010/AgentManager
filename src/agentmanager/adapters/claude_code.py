import json
import time
from pathlib import Path

from ..models import TaskContract
from .base import (
    AgentAdapter,
    AgentAdapterConfig,
    AgentRunResult,
    allowed_tools,
    build_prompt,
    classify_error,
    elapsed_ms,
    isolated_cli_environment,
    run_process,
)


def _parse_json_output(stdout: str) -> dict:
    text = stdout.strip()
    try:
        payload = json.loads(text)
    except ValueError:
        payload = None
        for line in reversed(text.splitlines()):
            try:
                candidate = json.loads(line)
            except ValueError:
                continue
            if isinstance(candidate, dict):
                payload = candidate
                break
    if not isinstance(payload, dict):
        raise ValueError("Claude Code 未返回 JSON 对象")
    return payload


class ClaudeCodeAdapter(AgentAdapter):
    def __init__(self, config: AgentAdapterConfig | None = None):
        self.config = config or AgentAdapterConfig()

    def run(self, task_contract: TaskContract, worktree_path: Path, timeout: int) -> AgentRunResult:
        started = time.perf_counter()
        command = [
            "claude", "-p", build_prompt(task_contract),
            "--output-format", "json",
            "--allowedTools", ",".join(allowed_tools(task_contract)),
            "--permission-mode", "dontAsk",
            "--max-turns", str(self.config.max_turns),
            "--bare",
        ]
        with isolated_cli_environment(self.config) as environment:
            exit_code, stdout, stderr, timed_out = run_process(command, worktree_path, timeout, environment)
        duration = elapsed_ms(started)
        if timed_out:
            return AgentRunResult(exit_code=exit_code, stdout=stdout, stderr=stderr, duration_ms=duration, error_kind="timeout")
        try:
            payload = _parse_json_output(stdout)
        except ValueError as error:
            kind = classify_error(stderr or stdout)
            return AgentRunResult(
                exit_code=exit_code, stdout=stdout, stderr=f"{stderr}\n{error}", duration_ms=duration, error_kind=kind
            )
        subtype = str(payload.get("subtype", ""))
        is_error = payload.get("is_error") is True or subtype.startswith("error")
        if exit_code != 0 or is_error or subtype != "success" or "result" not in payload:
            kind = classify_error(str(payload.get("result", "")) + stderr)
            return AgentRunResult(
                exit_code=exit_code,
                stdout=stdout,
                stderr=stderr,
                structured_output=payload,
                duration_ms=duration,
                error_kind=kind,
            )
        return AgentRunResult(
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            structured_output=payload,
            duration_ms=duration,
        )
