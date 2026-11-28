import json
import os
import subprocess
import tempfile
import time
from abc import ABC, abstractmethod
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..models import TaskContract


ErrorKind = Literal["auth", "rate_limit", "timeout", "scope_violation", "unknown"]


class AgentAdapterConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    env: dict[str, str] = Field(default_factory=dict)
    max_turns: int = Field(default=20, ge=1, le=100)


class AgentRunResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    exit_code: int
    stdout: str
    stderr: str
    structured_output: dict | str | None = None
    duration_ms: int = Field(ge=0)
    error_kind: ErrorKind | None = None


class AgentAdapter(ABC):
    @abstractmethod
    def run(self, task_contract: TaskContract, worktree_path: Path, timeout: int) -> AgentRunResult:
        raise NotImplementedError


def build_prompt(task_contract: TaskContract) -> str:
    return (
        "Implement only the following task contract. Do not modify files outside write_scope. "
        "Do not merge, commit, or run destructive git commands. Return a concise structured result.\n"
        + json.dumps(task_contract.model_dump(mode="json"), ensure_ascii=False, indent=2)
    )


def allowed_tools(task_contract: TaskContract) -> list[str]:
    tools = ["Read"]
    for pattern in task_contract.write_scope:
        tools.extend((f"Edit({pattern})", f"Write({pattern})"))
    return tools


def classify_error(text: str, timed_out: bool = False) -> ErrorKind:
    if timed_out:
        return "timeout"
    normalized = text.casefold()
    if any(term in normalized for term in ("401", "403", "unauthorized", "authentication", "invalid api key")):
        return "auth"
    if any(term in normalized for term in ("429", "rate limit", "rate_limit", "too many requests")):
        return "rate_limit"
    if any(term in normalized for term in ("scope violation", "outside write_scope", "permission denied by scope")):
        return "scope_violation"
    return "unknown"


@contextmanager
def isolated_cli_environment(config: AgentAdapterConfig):
    with tempfile.TemporaryDirectory(prefix="agentmanager-cli-") as directory:
        root = Path(directory)
        config_dir = root / "config"
        temp_dir = root / "tmp"
        config_dir.mkdir()
        temp_dir.mkdir()
        allowed = {
            "PATH", "PATHEXT", "SystemRoot", "WINDIR", "COMSPEC", "SYSTEMDRIVE",
            "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
        }
        environment = {key: value for key, value in os.environ.items() if key in allowed}
        environment.update(config.env)
        environment.update(
            {
                "HOME": str(root),
                "USERPROFILE": str(root),
                "CLAUDE_CONFIG_DIR": str(config_dir),
                "CODEX_HOME": str(config_dir),
                "TEMP": str(temp_dir),
                "TMP": str(temp_dir),
            }
        )
        yield environment


def run_process(command: list[str], cwd: Path, timeout: int, env: dict[str, str]) -> tuple[int, str, str, bool]:
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        creationflags=flags,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
        return process.returncode, stdout, stderr, False
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        else:
            os.killpg(process.pid, 9)
        stdout, stderr = process.communicate()
        return process.returncode if process.returncode is not None else -1, stdout, stderr, True


def elapsed_ms(started: float) -> int:
    return max(0, int((time.perf_counter() - started) * 1000))
