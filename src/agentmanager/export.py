from pathlib import Path

from .audit import contract_hash
from .models import TaskContract
from .store import atomic_write_json, atomic_write_text


def export_tasks(task: TaskContract, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    digest = contract_hash(task)
    markdown = output_dir / f"{task.id}.md"
    json_path = output_dir / f"{task.id}.json"
    lines = [
        f"# {task.id}: {task.goal}",
        "",
        f"contract_hash: `{digest}`",
        "",
        "## Goal",
        task.goal,
        "",
        "## Acceptance criteria",
        *[f"- {item}" for item in task.acceptance_criteria],
        "",
        "## Write scope",
        *[f"- `{item}`" for item in task.write_scope],
        "",
        "## Dependencies",
        ", ".join(task.depends_on) or "None",
        "",
        "## Stop rules",
        *[f"- {item}" for item in task.stop_rules],
        "",
        "## Validation",
        *[f"- `{item.command}` (cwd: `{item.cwd}`, exit: {item.expected_exit_code})" for item in task.validation],
    ]
    atomic_write_text(markdown, "\n".join(lines) + "\n")
    atomic_write_json(json_path, {"contract_hash": digest, "task": task.model_dump(mode="json")})
    return {"markdown": markdown, "json": json_path}
