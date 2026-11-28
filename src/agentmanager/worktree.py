import os
import re
import subprocess
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class PatchBundle(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    worktree_path: str
    branch: str
    patch: bytes
    files: list[str]
    untracked_files: list[str]


def _git(path: Path, *arguments: str, text: bool = True):
    return subprocess.run(
        ["git", "-C", str(path), *arguments],
        check=True,
        capture_output=True,
        text=text,
        encoding="utf-8" if text else None,
        errors="replace" if text else None,
    ).stdout


def _validate_task_id(task_id: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", task_id):
        raise ValueError("task_id 含有非法字符")


def _registered_worktrees(repo_path: Path) -> list[Path]:
    listing = _git(repo_path, "worktree", "list", "--porcelain")
    paths = []
    for line in listing.splitlines():
        if line.startswith("worktree "):
            paths.append(Path(line[len("worktree "):]).resolve())
    return paths


def create_worktree(repo_path: Path, task_id: str, base_ref: str = "HEAD") -> Path:
    _validate_task_id(task_id)
    repo = repo_path.resolve()
    base_commit = _git(repo, "rev-parse", "--verify", f"{base_ref}^{{commit}}").strip()
    worktree = repo.parent / f"{repo.name}-wt-{task_id}"
    if worktree.exists():
        if any(os.path.normcase(str(path)) == os.path.normcase(str(worktree.resolve())) for path in _registered_worktrees(repo)):
            return worktree
        raise FileExistsError(f"worktree 路径已存在但未注册：{worktree}")
    branch = f"agent/{task_id}"
    branches = _git(repo, "branch", "--format=%(refname:short)").splitlines()
    if branch in branches:
        _git(repo, "worktree", "add", str(worktree), branch)
    else:
        _git(repo, "worktree", "add", "-b", branch, str(worktree), base_commit)
    return worktree


def _changed_paths(worktree_path: Path) -> list[tuple[str, str]]:
    raw = _git(worktree_path, "status", "--porcelain=v1", "-z", "--untracked-files=all", text=False)
    entries = raw.split(b"\x00")
    changed = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if not entry:
            continue
        status = entry[:2].decode("ascii", errors="replace")
        path = entry[3:].decode("utf-8", errors="replace")
        changed.append((status, path))
        if "R" in status or "C" in status:
            index += 1
    return changed


def _glob_regex(pattern: str) -> re.Pattern:
    normalized = pattern.replace("\\", "/")
    if normalized.endswith("/"):
        normalized += "**"
    output = ["^"]
    index = 0
    while index < len(normalized):
        char = normalized[index]
        if char == "*":
            if index + 1 < len(normalized) and normalized[index + 1] == "*":
                index += 2
                if index < len(normalized) and normalized[index] == "/":
                    output.append("(?:.*/)?")
                    index += 1
                else:
                    output.append(".*")
                continue
            output.append("[^/]*")
        elif char == "?":
            output.append("[^/]")
        else:
            output.append(re.escape(char))
        index += 1
    output.append("$")
    return re.compile("".join(output), re.IGNORECASE if os.name == "nt" else 0)


def _escaped_links(worktree_path: Path) -> list[str]:
    root = worktree_path.resolve()
    escaped = []
    for directory, dirnames, filenames in os.walk(worktree_path, followlinks=False):
        for name in list(dirnames) + filenames:
            path = Path(directory) / name
            is_junction = getattr(path, "is_junction", lambda: False)()
            if not path.is_symlink() and not is_junction:
                continue
            try:
                resolved = path.resolve()
            except OSError:
                escaped.append(path.relative_to(worktree_path).as_posix())
                continue
            if not resolved.is_relative_to(root):
                escaped.append(path.relative_to(worktree_path).as_posix())
            if is_junction or path.is_symlink():
                dirnames.remove(name) if name in dirnames else None
    return sorted(set(escaped))


def check_scope_violation(worktree_path: Path, write_scope: list[str]) -> list[str]:
    patterns = [_glob_regex(pattern) for pattern in write_scope]
    violations = {path for _, path in _changed_paths(worktree_path) if not any(pattern.fullmatch(path) for pattern in patterns)}
    violations.update(_escaped_links(worktree_path))
    return sorted(violations)


def capture_patch(worktree_path: Path) -> PatchBundle:
    before = _changed_paths(worktree_path)
    untracked = [path for status, path in before if status == "??"]
    _git(worktree_path, "add", "-A")
    patch = _git(worktree_path, "diff", "--cached", "--binary", text=False)
    files = [path for _, path in _changed_paths(worktree_path)]
    branch = _git(worktree_path, "branch", "--show-current").strip()
    return PatchBundle(
        worktree_path=str(worktree_path.resolve()),
        branch=branch,
        patch=patch,
        files=files,
        untracked_files=untracked,
    )


def cleanup_worktree(
    worktree_path: Path,
    repo_path: Path | None = None,
    keep_on_failure: bool = True,
    failed: bool = False,
) -> bool:
    if failed and keep_on_failure:
        return False
    repo = repo_path.resolve() if repo_path else Path(
        _git(worktree_path, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    ).parent
    try:
        _git(repo, "worktree", "remove", "--force", str(worktree_path))
    except subprocess.CalledProcessError:
        return False
    return not worktree_path.exists()
