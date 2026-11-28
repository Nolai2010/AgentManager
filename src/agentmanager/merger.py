import re
import subprocess
from pathlib import Path

from .metrics import update_metrics
from .models import ExecutionRecord, MergeConflict, MergeReport, TaskContract, ValidationStatus
from .scheduler import topological_layers
from .store import atomic_write_json


def _git(repo: Path, *arguments: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _conflict_files(output: str) -> list[str]:
    files = []
    patterns = [
        r"error: (.+?): (?:patch does not apply|already exists|does not match index)",
        r"patch failed: (.+)",
    ]
    for pattern in patterns:
        files.extend(re.findall(pattern, output))
    return sorted(set(files)) or ["(unknown)"]


def _save(repo: Path, run_dir: Path, execution: ExecutionRecord, report: MergeReport) -> MergeReport:
    atomic_write_json(run_dir / "execution.json", execution)
    atomic_write_json(run_dir / "merge_report.json", report)
    update_metrics(run_dir, execution)
    return report


def execute_validations(task: TaskContract, repo_path: Path) -> ValidationStatus:
    repo = repo_path.resolve()
    for validation in task.validation:
        cwd = (repo / validation.cwd).resolve()
        if not cwd.is_relative_to(repo):
            return "ERROR"
        try:
            result = subprocess.run(
                validation.command,
                cwd=cwd,
                shell=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return "ERROR"
        if result.returncode != validation.expected_exit_code:
            return "FAILED"
    return "PASSED"


def merge_run(
    repo_path: Path,
    run_dir: Path,
    tasks: list[TaskContract],
    execution: ExecutionRecord | None = None,
    validation_enabled: bool = False,
    selected_task_ids: list[str] | None = None,
) -> MergeReport:
    repo = repo_path.resolve()
    execution = execution or ExecutionRecord.model_validate_json((run_dir / "execution.json").read_text(encoding="utf-8"))
    by_id = {item.task_id: item for item in execution.tasks}
    report = MergeReport(run_id=run_dir.name, validation_enabled=validation_enabled)
    applied_patches: list[tuple[str, Path, set[str]]] = []
    ordered = [task for layer in topological_layers(tasks) for task in layer]
    for task in ordered:
        if selected_task_ids is not None and task.id not in selected_task_ids:
            continue
        state = by_id[task.id]
        if state.status != "done" or not state.patch_path:
            continue
        if state.scope_drift or not state.audit_path or not Path(state.audit_path).is_file():
            state.status = "failed"
            state.error = "execution audit missing or scope check failed"
            report.status = "failed"
            report.error = state.error
            return _save(repo, run_dir, execution, report)
        patch_path = Path(state.patch_path)
        checked = _git(repo, "apply", "--check", str(patch_path))
        if checked.returncode != 0:
            files = _conflict_files(checked.stderr + checked.stdout)
            prior = [str(path) for _, path, prior_files in applied_patches if prior_files.intersection(files)]
            report.status = "conflict"
            report.conflicts.append(
                MergeConflict(
                    task_id=task.id,
                    files=files,
                    patch_path=str(patch_path),
                    conflicting_patch_paths=prior,
                    suggestion="人工比较冲突文件与双方 patch；决定保留哪一侧后手动修改，再重新校验。",
                )
            )
            state.status = "conflict"
            state.error = "patch apply 预检失败"
            return _save(repo, run_dir, execution, report)
        applied = _git(repo, "apply", str(patch_path))
        if applied.returncode != 0:
            files = _conflict_files(applied.stderr + applied.stdout)
            prior = [str(path) for _, path, prior_files in applied_patches if prior_files.intersection(files)]
            report.status = "conflict"
            report.conflicts.append(
                MergeConflict(
                    task_id=task.id,
                    files=files,
                    patch_path=str(patch_path),
                    conflicting_patch_paths=prior,
                    suggestion="人工比较冲突文件与双方 patch；决定保留哪一侧后手动修改，再重新校验。",
                )
            )
            state.status = "conflict"
            state.error = "patch apply 失败"
            return _save(repo, run_dir, execution, report)
        report.applied_tasks.append(task.id)
        applied_patches.append((task.id, patch_path, set(state.files)))
        if validation_enabled:
            state.validation_status = execute_validations(task, repo)
            if state.validation_status != "PASSED":
                state.status = "failed"
                state.error = f"validation {state.validation_status}"
                report.status = "failed"
                report.error = state.error
                return _save(repo, run_dir, execution, report)
        else:
            state.validation_status = "NOT_RUN"
    report.status = "applied"
    return _save(repo, run_dir, execution, report)


def discard_patch(run_dir: Path, task_id: str) -> ExecutionRecord:
    execution = ExecutionRecord.model_validate_json((run_dir / "execution.json").read_text(encoding="utf-8"))
    for state in execution.tasks:
        if state.task_id == task_id:
            state.status = "failed"
            state.error = "patch discarded by user"
    atomic_write_json(run_dir / "execution.json", execution)
    return execution
