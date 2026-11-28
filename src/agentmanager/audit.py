import hashlib
import json
import platform
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .models import AuditRecord, TaskContract
from .store import utc_now
from .worktree import _glob_regex


@dataclass
class GitSnapshot:
    staged_diff: list[str]
    unstaged_diff: list[str]
    statuses: list[tuple[str, str]]


def _git(path: Path, *arguments: str, text: bool = True):
    return subprocess.run(
        ["git", "-C", str(path), *arguments],
        check=True,
        capture_output=True,
        text=text,
        encoding="utf-8" if text else None,
        errors="replace" if text else None,
    ).stdout


def _names(output: bytes) -> list[str]:
    return [item.decode("utf-8", errors="replace") for item in output.split(b"\x00") if item]


def snapshot_repository(path: Path) -> GitSnapshot:
    staged = _names(_git(path, "diff", "--cached", "--name-only", "-z", text=False))
    unstaged = _names(_git(path, "diff", "--name-only", "-z", text=False))
    raw = _git(path, "status", "--porcelain=v1", "-z", "--untracked-files=all", text=False)
    entries = raw.split(b"\x00")
    statuses = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if not entry:
            continue
        status = entry[:2].decode("ascii", errors="replace")
        name = entry[3:].decode("utf-8", errors="replace")
        statuses.append((status, name))
        if "R" in status or "C" in status:
            index += 1
    return GitSnapshot(staged, unstaged, statuses)


def preflight_repository(repo_path: Path) -> tuple[str, bool]:
    head = _git(repo_path, "rev-parse", "HEAD").strip()
    return head, not snapshot_repository(repo_path).statuses


def contract_hash(task: TaskContract) -> str:
    payload = json.dumps(task.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _submodule_changes(path: Path) -> list[str]:
    changes = set()
    for arguments in (("diff", "--cached", "--raw"), ("diff", "--raw")):
        for line in _git(path, *arguments).splitlines():
            parts = line.split("\t")
            if len(parts) >= 2 and ("160000" in parts[0].split()):
                changes.add(parts[-1])
    return sorted(changes)


def capture_audit(
    run_dir: Path,
    task: TaskContract,
    repo_path: Path,
    worktree_path: Path | None,
    base_head: str,
    pre_clean: bool,
    pre_snapshot: GitSnapshot | None = None,
    path: Path | None = None,
) -> AuditRecord:
    pre = pre_snapshot or snapshot_repository(worktree_path or repo_path)
    post = snapshot_repository(worktree_path or repo_path)
    added = sorted({name for status, name in post.statuses if status == "A " or status == "??"})
    deleted = sorted({name for status, name in post.statuses if status == "D " or status == " D"})
    renamed = sorted({name for status, name in post.statuses if "R" in status})
    untracked = sorted({name for status, name in post.statuses if status == "??"})
    changed = sorted({name for _, name in post.statuses})
    matches = {name: any(_glob_regex(pattern).fullmatch(name) for pattern in task.write_scope) for name in changed}
    audit_path = path or run_dir / "audit" / f"{task.id}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}-{uuid4().hex[:6]}.json"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    record = AuditRecord(
        task_id=task.id,
        path=str(audit_path),
        base_head=base_head,
        pre_clean=pre_clean,
        pre_staged_diff=pre.staged_diff,
        pre_unstaged_diff=pre.unstaged_diff,
        staged_diff=post.staged_diff,
        unstaged_diff=post.unstaged_diff,
        added=added,
        deleted=deleted,
        renamed=renamed,
        untracked=untracked,
        submodule_changes=_submodule_changes(worktree_path or repo_path),
        changed_files=changed,
        declared_scope=task.write_scope,
        glob_matches=matches,
        contract_hash=contract_hash(task),
        created_at=utc_now(),
        tool_versions={
            "git": _git(repo_path, "--version").strip(),
            "python": platform.python_version(),
            "os": f"{platform.system()} {platform.release()}",
        },
    )
    with audit_path.open("x", encoding="utf-8") as handle:
        json.dump(record.model_dump(mode="json"), handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return record
