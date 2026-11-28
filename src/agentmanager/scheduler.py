import re
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from .adapters.base import AgentAdapter, AgentRunResult
from .models import ExecutionRecord, TaskContract, TaskExecution
from .provider import redact_secrets
from .store import atomic_write_bytes, atomic_write_json, atomic_write_text, utc_now
from .worktree import capture_patch, check_scope_violation, cleanup_worktree, create_worktree


def topological_layers(tasks: list[TaskContract]) -> list[list[TaskContract]]:
    by_id = {task.id: task for task in tasks}
    if len(by_id) != len(tasks):
        raise ValueError("任务 ID 重复")
    for task in tasks:
        missing = [dependency for dependency in task.depends_on if dependency not in by_id]
        if missing:
            raise ValueError(f"{task.id} 依赖不存在的任务：{', '.join(missing)}")
    remaining = set(by_id)
    completed: set[str] = set()
    layers = []
    while remaining:
        layer = [by_id[task_id] for task_id in by_id if task_id in remaining and set(by_id[task_id].depends_on) <= completed]
        if not layer:
            raise ValueError("任务依赖存在环")
        layers.append(layer)
        completed.update(task.id for task in layer)
        remaining.difference_update(task.id for task in layer)
    return layers


def _literal_prefix(pattern: str) -> str:
    normalized = pattern.replace("\\", "/")
    return re.split(r"[*?\[]", normalized, maxsplit=1)[0]


def _matches(pattern: str, path: str) -> bool:
    from .worktree import _glob_regex

    return _glob_regex(pattern).fullmatch(path) is not None


def scopes_overlap(left: list[str], right: list[str]) -> bool:
    for first in left:
        for second in right:
            if first == second:
                return True
            if not any(char in first for char in "*?[") and _matches(second, first):
                return True
            if not any(char in second for char in "*?[") and _matches(first, second):
                return True
            first_prefix = _literal_prefix(first)
            second_prefix = _literal_prefix(second)
            if first_prefix.startswith(second_prefix) or second_prefix.startswith(first_prefix):
                return True
    return False


def _write_task_logs(run_dir: Path, task_id: str, stdout: str, stderr: str, secrets: list[str]) -> None:
    atomic_write_text(run_dir / "logs" / f"{task_id}.stdout.log", redact_secrets(stdout, secrets))
    atomic_write_text(run_dir / "logs" / f"{task_id}.stderr.log", redact_secrets(stderr, secrets))


def _run_one(
    task: TaskContract,
    repo_path: Path,
    run_dir: Path,
    adapter: AgentAdapter,
    timeout: int,
    secrets: list[str],
    on_event: Callable[[dict], None] | None,
) -> TaskExecution:
    execution = TaskExecution(task_id=task.id, status="running", started_at=utc_now())
    if on_event:
        on_event({"task_id": task.id, "status": "running", "message": "create worktree"})
    worktree = None
    try:
        worktree = create_worktree(repo_path, task.id)
        execution.worktree_path = str(worktree)
        execution.branch = f"agent/{task.id}"
        result: AgentRunResult = adapter.run(task, worktree, timeout)
        execution.duration_ms = result.duration_ms
        _write_task_logs(run_dir, task.id, result.stdout, result.stderr, secrets)
        if result.error_kind is not None or result.exit_code != 0:
            execution.status = "failed"
            execution.error_kind = result.error_kind or "unknown"
            execution.error = f"adapter failed: exit_code={result.exit_code}, error_kind={execution.error_kind}"
            return execution
        violations = check_scope_violation(worktree, task.write_scope)
        if violations:
            execution.status = "failed"
            execution.error_kind = "scope_violation"
            execution.error = "write_scope 越界：" + ", ".join(violations)
            return execution
        bundle = capture_patch(worktree)
        patch_path = run_dir / "patches" / f"{task.id}.patch"
        atomic_write_bytes(patch_path, bundle.patch)
        execution.patch_path = str(patch_path)
        execution.files = bundle.files
        execution.untracked_files = bundle.untracked_files
        if not cleanup_worktree(worktree, repo_path, keep_on_failure=True):
            execution.status = "failed"
            execution.error = "worktree cleanup 失败，现场已保留"
            return execution
        execution.status = "done"
        return execution
    except Exception as error:
        execution.status = "failed"
        execution.error_kind = execution.error_kind or "unknown"
        execution.error = redact_secrets(str(error), secrets)
        return execution
    finally:
        execution.finished_at = utc_now()
        atomic_write_json(run_dir / "worktrees" / f"{task.id}.json", execution)
        if on_event:
            on_event({"task_id": task.id, "status": execution.status, "message": execution.error or ""})


def schedule_tasks(
    tasks: list[TaskContract],
    repo_path: Path,
    run_dir: Path,
    adapter: AgentAdapter,
    concurrency: int = 4,
    timeout: int = 900,
    secrets: list[str] | None = None,
    on_event: Callable[[dict], None] | None = None,
) -> ExecutionRecord:
    if not 1 <= concurrency <= 8:
        raise ValueError("concurrency 必须在 1 到 8 之间")
    if timeout <= 0:
        raise ValueError("timeout 必须大于 0")
    secret_values = secrets or []
    now = utc_now()
    record = ExecutionRecord(
        run_id=run_dir.name,
        adapter=adapter.__class__.__name__,
        concurrency=concurrency,
        tasks=[TaskExecution(task_id=task.id) for task in tasks],
        created_at=now,
        updated_at=now,
    )
    task_positions = {item.task_id: index for index, item in enumerate(record.tasks)}
    by_id = {item.task_id: item for item in record.tasks}
    atomic_write_json(run_dir / "execution.json", record)

    def persist() -> None:
        record.updated_at = utc_now()
        atomic_write_json(run_dir / "execution.json", record)

    with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="agentmanager-task") as pool:
        for layer in topological_layers(tasks):
            pending = list(layer)
            active = {}
            while pending or active:
                for task in list(pending):
                    if len(active) >= concurrency:
                        break
                    conflicts = [other.id for other in active.values() if scopes_overlap(task.write_scope, other.write_scope)]
                    if conflicts:
                        by_id[task.id].queue_reason = "shared write_scope with " + ", ".join(conflicts)
                        continue
                    by_id[task.id].status = "running"
                    future = pool.submit(_run_one, task, repo_path, run_dir, adapter, timeout, secret_values, on_event)
                    active[future] = task
                    pending.remove(task)
                    persist()
                if not active:
                    if pending:
                        task = pending.pop(0)
                        by_id[task.id].status = "running"
                        future = pool.submit(_run_one, task, repo_path, run_dir, adapter, timeout, secret_values, on_event)
                        active[future] = task
                        persist()
                    else:
                        break
                finished, _ = wait(active, return_when=FIRST_COMPLETED)
                for future in finished:
                    task = active.pop(future)
                    result = future.result()
                    result.queue_reason = by_id[task.id].queue_reason
                    record.tasks[task_positions[task.id]] = result
                    by_id[task.id] = result
                    persist()
    record.status = "completed" if all(item.status == "done" for item in record.tasks) else "failed"
    persist()
    return record
