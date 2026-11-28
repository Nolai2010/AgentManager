from .models import PlanningResult, Specification


def render_spec(spec: Specification) -> str:
    lines = [f"# {spec.title}", "", spec.summary, "", "## 需求", ""]
    for requirement in spec.requirements:
        lines.append(f"- **{requirement.id}（{requirement.priority}）**：{requirement.statement}")
    lines.extend(["", "## 非目标", ""])
    lines.extend(f"- {item}" for item in spec.non_goals)
    if not spec.non_goals:
        lines.append("- 未声明")
    lines.extend(["", "## 假设", ""])
    lines.extend(f"- {item}" for item in spec.assumptions)
    if not spec.assumptions:
        lines.append("- 未声明")
    return "\n".join(lines) + "\n"


def render_tasks(result: PlanningResult) -> str:
    if result.status == "needs_clarification":
        lines = ["# 任务契约", "", "待澄清，不生成任务。", "", "## 最小问题清单", ""]
        for question in result.questions:
            lines.append(f"- **{question.id}（{question.kind}）**：{question.question}")
        return "\n".join(lines) + "\n"

    lines = ["# 任务契约", ""]
    for task in result.tasks:
        lines.extend(
            [
                f"## {task.id}：{task.goal}",
                "",
                f"- requirement_ids：{', '.join(task.requirement_ids)}",
                f"- depends_on：{', '.join(task.depends_on) if task.depends_on else '无'}",
                "",
                "### acceptance_criteria",
                "",
            ]
        )
        lines.extend(f"- {criterion}" for criterion in task.acceptance_criteria)
        lines.extend(["", "### write_scope", ""])
        lines.extend(f"- `{pattern}`" for pattern in task.write_scope)
        lines.extend(["", "### stop_rules", ""])
        lines.extend(f"- {rule}" for rule in task.stop_rules)
        lines.extend(["", "### validation", ""])
        for command in task.validation:
            lines.append(f"- 工作目录：`{command.cwd}`；期望退出码：{command.expected_exit_code}")
            lines.extend(f"    {line}" for line in command.command.splitlines())
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
