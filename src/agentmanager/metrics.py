import hashlib
import json
import platform
import subprocess
from pathlib import Path

from .models import ExecutionRecord
from .skills import default_skills_root
from .store import atomic_write_text


def skill_config_hash() -> str:
    digest = hashlib.sha256()
    for path in sorted(default_skills_root().glob("*/SKILL.md")):
        digest.update(path.relative_to(default_skills_root()).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def environment_versions() -> dict[str, str]:
    git = subprocess.run(["git", "--version"], capture_output=True, text=True, encoding="utf-8", check=False).stdout.strip()
    return {"os": f"{platform.system()} {platform.release()}", "python": platform.python_version(), "git": git}


def agent_type(name: str) -> str:
    normalized = name.lower()
    if "claude" in normalized:
        return "claude_code"
    if "codex" in normalized:
        return "codex"
    if "qoder" in normalized:
        return "qoder"
    return "fake"


def write_metrics(
    run_dir: Path,
    execution: ExecutionRecord,
    model_id: str = "unknown",
    model_version: str = "unknown",
    provider_mode: str | None = None,
    agent: str | None = None,
    skill_hash: str | None = None,
    task_type: str = "other",
    env: dict[str, str] | None = None,
) -> dict:
    kind = agent or agent_type(execution.adapter)
    payload = {
        "run_id": execution.run_id,
        "model_id": model_id,
        "model_version": model_version,
        "provider_mode": provider_mode,
        "agent_type": kind,
        "skill_config_hash": skill_hash or skill_config_hash(),
        "task_type": task_type,
        "concurrency": execution.concurrency,
        "env": env or environment_versions(),
        "tasks": [],
    }
    for state in execution.tasks:
        payload["tasks"].append(
            {
                "task_id": state.task_id,
                "status": state.status,
                "scope_violation": state.error_kind == "scope_violation" or state.scope_drift,
                "scope_drift": state.scope_drift,
                "scope_violation_files": state.scope_violation_files,
                "merge_conflict": state.status == "conflict",
                "adapter_error": state.error_kind not in {None, "scope_violation"},
                "validation_status": state.validation_status,
                "validation_failed": state.validation_status in {"FAILED", "ERROR"},
                "structural_drift": state.structural_drift,
                "structural_pass": not state.structural_drift,
                "semantic_pass": "unknown",
                "execution_pass": state.status == "done" and kind != "fake",
                "intent_review_required": state.intent_review_required,
                "human_edit_minutes": "unknown",
            }
        )
    atomic_write_text(run_dir / "metrics.json", json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return payload


def update_metrics(run_dir: Path, execution: ExecutionRecord) -> dict:
    path = run_dir / "metrics.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return write_metrics(
        run_dir,
        execution,
        model_id=previous.get("model_id", "unknown"),
        model_version=previous.get("model_version", "unknown"),
        provider_mode=previous.get("provider_mode"),
        agent=previous.get("agent_type"),
        skill_hash=previous.get("skill_config_hash"),
        task_type=previous.get("task_type", "other"),
        env=previous.get("env"),
    )
