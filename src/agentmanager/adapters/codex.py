import json
import time
from pathlib import Path

from ..models import TaskContract
from .base import (
    AgentAdapter,
    AgentAdapterConfig,
    AgentRunResult,
    build_prompt,
    classify_error,
    elapsed_ms,
    isolated_cli_environment,
    run_process,
)


def _structured_value(text: str) -> dict | str:
    try:
        payload = json.loads(text)
    except ValueError:
        return text
    return payload if isinstance(payload, dict) else text


def _parse_codex(stdout: str, output_text: str | None) -> tuple[dict | str | None, str]:
    final_text = output_text.strip() if output_text and output_text.strip() else None
    error_text = ""
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            return None, "Codex JSONL 存在截断或非法行"
        if not isinstance(event, dict):
            return None, "Codex JSONL 行必须是对象"
        event_type = str(event.get("type", ""))
        if event_type in {"error", "turn.failed"} or event.get("is_error") is True:
            error_text = str(event.get("message") or event.get("error") or event)
        item = event.get("item")
        if event_type == "item.completed" and isinstance(item, dict) and item.get("type") == "agent_message":
            final_text = str(item.get("text", ""))
        elif event_type == "agent_message" and isinstance(event.get("message"), str):
            final_text = event["message"]
        elif event_type == "turn.completed" and isinstance(event.get("result"), str):
            final_text = event["result"]
    if error_text:
        return None, error_text
    if final_text is None:
        return None, "Codex 未返回最终结果"
    return _structured_value(final_text), ""


class CodexAdapter(AgentAdapter):
    def __init__(self, config: AgentAdapterConfig | None = None):
        self.config = config or AgentAdapterConfig()

    def run(self, task_contract: TaskContract, worktree_path: Path, timeout: int) -> AgentRunResult:
        started = time.perf_counter()
        with isolated_cli_environment(self.config) as environment:
            output_path = Path(environment["CODEX_HOME"]).parent / "output.json"
            command = [
                "codex", "exec", build_prompt(task_contract),
                "--json",
                "--sandbox", "workspace-write",
                "--skip-git-repo-check",
                "-o", str(output_path),
            ]
            exit_code, stdout, stderr, timed_out = run_process(command, worktree_path, timeout, environment)
            output_text = output_path.read_text(encoding="utf-8") if output_path.is_file() else None
        duration = elapsed_ms(started)
        if timed_out:
            return AgentRunResult(exit_code=exit_code, stdout=stdout, stderr=stderr, duration_ms=duration, error_kind="timeout")
        structured, parse_error = _parse_codex(stdout, output_text)
        if exit_code != 0 or parse_error:
            kind = classify_error(parse_error + stderr + stdout)
            return AgentRunResult(
                exit_code=exit_code,
                stdout=stdout,
                stderr=stderr or parse_error,
                structured_output=structured,
                duration_ms=duration,
                error_kind=kind,
            )
        return AgentRunResult(
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            structured_output=structured,
            duration_ms=duration,
        )
