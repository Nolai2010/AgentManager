from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .models import PlanningResult


class ValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    code: str
    path: str
    message: str


class ValidationReport(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    valid: bool
    issues: list[ValidationIssue] = Field(default_factory=list)


def _path(parts: tuple[Any, ...]) -> str:
    if not parts:
        return "$"
    result = "$"
    for part in parts:
        result += f"[{part}]" if isinstance(part, int) else f".{part}"
    return result


def _semantic_issues(result: PlanningResult) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    def add(code: str, path: str, message: str) -> None:
        issues.append(ValidationIssue(code=code, path=path, message=message))

    if result.status == "ready":
        if not 3 <= len(result.tasks) <= 8:
            add("ready_task_count", "$.tasks", "ready 状态必须包含 3–8 个任务")
        if result.questions:
            add("ready_questions", "$.questions", "ready 状态不能包含阻断问题")
    else:
        if not 1 <= len(result.questions) <= 3:
            add("clarification_questions", "$.questions", "needs_clarification 状态必须包含 1–3 个问题")
        if result.tasks:
            add("clarification_tasks", "$.tasks", "needs_clarification 状态不能生成任务")

    requirement_ids = [item.id for item in result.spec.requirements]
    if len(requirement_ids) != len(set(requirement_ids)):
        add("duplicate_requirement", "$.spec.requirements", "需求编号不能重复")

    question_ids = [item.id for item in result.questions]
    if len(question_ids) != len(set(question_ids)):
        add("duplicate_question", "$.questions", "澄清问题编号不能重复")

    for index, question in enumerate(result.questions):
        for blocked in question.blocks:
            if blocked not in requirement_ids:
                add("unknown_blocked_requirement", f"$.questions[{index}].blocks", f"未知需求编号：{blocked}")

    task_ids = [task.id for task in result.tasks]
    if len(task_ids) != len(set(task_ids)):
        add("duplicate_task", "$.tasks", "任务编号不能重复")

    known_tasks = set(task_ids)
    known_requirements = set(requirement_ids)
    covered_requirements: set[str] = set()
    goals: set[str] = set()
    vague_markers = ("待定", "适当", "合理", "尽量", "等等", "todo", "tbd")

    for index, task in enumerate(result.tasks):
        base = f"$.tasks[{index}]"
        if task.goal in goals:
            add("duplicate_goal", f"{base}.goal", "任务目标不能重复")
        goals.add(task.goal)

        for requirement_id in task.requirement_ids:
            if requirement_id not in known_requirements:
                add("unknown_requirement", f"{base}.requirement_ids", f"未知需求编号：{requirement_id}")
            else:
                covered_requirements.add(requirement_id)

        if len(task.acceptance_criteria) != len(set(task.acceptance_criteria)):
            add("duplicate_acceptance", f"{base}.acceptance_criteria", "同一任务的验收条件不能重复")
        for criterion_index, criterion in enumerate(task.acceptance_criteria):
            if any(marker in criterion.casefold() for marker in vague_markers):
                add(
                    "acceptance_not_decidable",
                    f"{base}.acceptance_criteria[{criterion_index}]",
                    "验收条件必须可判定，不能使用待定、合理、适当等模糊表述",
                )

        for dependency_index, dependency in enumerate(task.depends_on):
            if dependency == task.id:
                add("self_dependency", f"{base}.depends_on[{dependency_index}]", "任务不能依赖自己")
            elif dependency not in known_tasks:
                add("unknown_dependency", f"{base}.depends_on[{dependency_index}]", f"未知任务依赖：{dependency}")

        for command_index, command in enumerate(task.validation):
            normalized = command.cwd.replace("\\", "/")
            if (
                normalized.startswith(("/", "~"))
                or ".." in normalized.split("/")
                or ":" in normalized
                or "\x00" in command.command
            ):
                add(
                    "unsafe_validation_cwd",
                    f"{base}.validation[{command_index}].cwd",
                    "验证命令的工作目录必须是安全的相对路径",
                )

    if result.status == "ready":
        for requirement_id in requirement_ids:
            if requirement_id not in covered_requirements:
                add("uncovered_requirement", "$.tasks", f"需求 {requirement_id} 没有被任何任务覆盖")

    if _has_cycle(task_ids, result.tasks):
        add("dependency_cycle", "$.tasks", "任务依赖不能形成环")

    return issues


def _has_cycle(task_ids: list[str], tasks: list) -> bool:
    dependencies = {task.id: list(task.depends_on) for task in tasks if task.id in task_ids}
    state: dict[str, int] = {}

    def visit(task_id: str) -> bool:
        if state.get(task_id) == 1:
            return True
        if state.get(task_id) == 2:
            return False
        state[task_id] = 1
        for dependency in dependencies.get(task_id, []):
            if dependency in dependencies and visit(dependency):
                return True
        state[task_id] = 2
        return False

    return any(visit(task_id) for task_id in dependencies)


def validate_planning_payload(payload: object) -> tuple[ValidationReport, PlanningResult | None]:
    try:
        result = PlanningResult.model_validate(payload)
    except ValidationError as error:
        issues = [
            ValidationIssue(
                code="schema_validation",
                path=_path(tuple(item["loc"])),
                message=item["msg"],
            )
            for item in error.errors(include_input=False)
        ]
        return ValidationReport(valid=False, issues=issues), None

    issues = _semantic_issues(result)
    return ValidationReport(valid=not issues, issues=issues), result if not issues else None


def error_feedback(report: ValidationReport) -> str:
    lines = [f"{issue.path}: {issue.message} [{issue.code}]" for issue in report.issues]
    return "\n".join(lines)[:6000]


def _count_fields(value: object) -> int:
    if isinstance(value, dict):
        return len(value) + sum(_count_fields(item) for item in value.values())
    if isinstance(value, list):
        return sum(_count_fields(item) for item in value)
    return 0


def unexpected_field_rate(payload: object) -> float:
    total = _count_fields(payload)
    if total == 0:
        return 0.0
    try:
        PlanningResult.model_validate(payload)
        return 0.0
    except ValidationError as error:
        extras = sum(item["type"] == "extra_forbidden" for item in error.errors())
        return extras / total
