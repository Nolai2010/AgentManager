from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


PlanningStatus = Literal["ready", "needs_clarification"]
Priority = Literal["must", "should", "could"]
QuestionKind = Literal["business_rule", "state_transition", "conflict", "acceptance", "scope"]
OutputMode = Literal["STRICT_SCHEMA", "JSON_SCHEMA", "VALIDATOR_RETRY"]
TaskId = Literal["T01", "T02", "T03", "T04", "T05", "T06", "T07", "T08"]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Requirement(ContractModel):
    id: str = Field(pattern=r"^R[0-9]{2}$")
    statement: str = Field(min_length=1, max_length=500)
    priority: Priority


class Specification(ContractModel):
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=1000)
    requirements: list[Requirement] = Field(min_length=1, max_length=12)
    non_goals: list[str] = Field(max_length=8)
    assumptions: list[str] = Field(max_length=8)

    @field_validator("non_goals", "assumptions")
    @classmethod
    def reject_blank_items(cls, value):
        if any(not item.strip() for item in value):
            raise ValueError("列表项不能为空")
        return value


class ClarificationQuestion(ContractModel):
    id: str = Field(pattern=r"^Q[0-9]{2}$")
    kind: QuestionKind
    question: str = Field(min_length=1, max_length=500)
    blocks: list[str] = Field(max_length=12)

    @field_validator("blocks")
    @classmethod
    def validate_requirement_ids(cls, value):
        if any(len(item) != 3 or not item.startswith("R") or not item[1:].isdigit() for item in value):
            raise ValueError("blocks 必须包含 R 开头的需求编号")
        return value


class ValidationCommand(ContractModel):
    command: str = Field(min_length=1, max_length=500)
    cwd: str = Field(min_length=1, max_length=200)
    expected_exit_code: Literal[0]


class TaskContract(ContractModel):
    id: TaskId
    goal: str = Field(min_length=1, max_length=500)
    requirement_ids: list[str] = Field(min_length=1, max_length=12)
    acceptance_criteria: list[str] = Field(min_length=3, max_length=7)
    write_scope: list[str] = Field(min_length=1, max_length=12)
    depends_on: list[TaskId]
    stop_rules: list[str] = Field(min_length=1, max_length=5)
    validation: list[ValidationCommand] = Field(min_length=1, max_length=5)

    @field_validator("requirement_ids", "acceptance_criteria", "stop_rules")
    @classmethod
    def reject_blank_items(cls, value):
        if any(not item.strip() for item in value):
            raise ValueError("列表项不能为空")
        return value

    @field_validator("write_scope")
    @classmethod
    def validate_relative_globs(cls, value):
        for pattern in value:
            normalized = pattern.replace("\\", "/")
            if (
                not normalized.strip()
                or normalized.startswith(("/", "~"))
                or ".." in normalized.split("/")
                or ":" in normalized
                or "\x00" in normalized
                or normalized != normalized.strip()
                or any(part.endswith((" ", ".")) for part in normalized.split("/"))
            ):
                raise ValueError(f"write_scope 必须是安全的相对 glob：{pattern!r}")
        return value


class PlanningResult(ContractModel):
    schema_version: Literal["1.0"]
    status: PlanningStatus
    spec: Specification
    questions: list[ClarificationQuestion] = Field(max_length=3)
    tasks: list[TaskContract] = Field(max_length=8)


TaskExecutionStatus = Literal["pending", "running", "done", "failed", "conflict"]
RuntimeErrorKind = Literal["auth", "rate_limit", "timeout", "scope_violation", "unknown"]
ValidationStatus = Literal["NOT_RUN", "FAILED", "PASSED", "ERROR"]


class AuditRecord(ContractModel):
    task_id: str
    path: str
    base_head: str
    pre_clean: bool
    pre_staged_diff: list[str] = Field(default_factory=list)
    pre_unstaged_diff: list[str] = Field(default_factory=list)
    staged_diff: list[str] = Field(default_factory=list)
    unstaged_diff: list[str] = Field(default_factory=list)
    added: list[str] = Field(default_factory=list)
    deleted: list[str] = Field(default_factory=list)
    renamed: list[str] = Field(default_factory=list)
    untracked: list[str] = Field(default_factory=list)
    submodule_changes: list[str] = Field(default_factory=list)
    changed_files: list[str] = Field(default_factory=list)
    declared_scope: list[str]
    glob_matches: dict[str, bool]
    contract_hash: str
    created_at: str
    tool_versions: dict[str, str]


class TaskExecution(ContractModel):
    task_id: str
    status: TaskExecutionStatus = "pending"
    worktree_path: str | None = None
    branch: str | None = None
    queue_reason: str = ""
    error_kind: RuntimeErrorKind | None = None
    error: str | None = None
    patch_path: str | None = None
    files: list[str] = Field(default_factory=list)
    untracked_files: list[str] = Field(default_factory=list)
    duration_ms: int | None = Field(default=None, ge=0)
    started_at: str | None = None
    finished_at: str | None = None
    validation_status: ValidationStatus = "NOT_RUN"
    scope_drift: bool = False
    scope_violation_files: list[str] = Field(default_factory=list)
    structural_drift: bool = False
    intent_review_required: bool = False
    audit_path: str | None = None
    metrics_path: str | None = None


class ExecutionRecord(ContractModel):
    run_id: str
    adapter: str
    concurrency: int = Field(ge=1, le=8)
    status: Literal["running", "completed", "failed"] = "running"
    tasks: list[TaskExecution]
    created_at: str
    updated_at: str


class MergeConflict(ContractModel):
    task_id: str
    files: list[str]
    patch_path: str
    conflicting_patch_paths: list[str] = Field(default_factory=list)
    suggestion: str


class MergeReport(ContractModel):
    run_id: str
    status: Literal["pending", "applied", "conflict", "failed"] = "pending"
    applied_tasks: list[str] = Field(default_factory=list)
    conflicts: list[MergeConflict] = Field(default_factory=list)
    validation_enabled: bool = False
    error: str | None = None


class TokenUsage(ContractModel):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)


class ProbeResult(ContractModel):
    mode: OutputMode
    json_schema_supported: bool
    strict_supported: bool
    evidence: str = Field(min_length=1, max_length=500)
    probe_calls: int = Field(default=0, ge=0, le=2)
    usage: TokenUsage = Field(default_factory=TokenUsage)


def planning_json_schema() -> dict:
    return PlanningResult.model_json_schema(mode="serialization")
