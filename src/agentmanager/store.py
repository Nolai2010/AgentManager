import json
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from .models import ExecutionRecord, MergeReport, OutputMode, PlanningResult, ProbeResult, TokenUsage
from .provider import redact_secrets
from .render import render_spec, render_tasks
from .validator import ValidationReport, validate_planning_payload


class RunRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    run_id: str
    created_at: str
    updated_at: str
    request: str
    base_url: str
    model: str
    mode: OutputMode | None = None
    probe: ProbeResult | None = None
    result: PlanningResult | None = None
    validation: ValidationReport | None = None
    attempts: int = Field(default=0, ge=0, le=3)
    first_attempt_failed: bool = False
    repair_failed: bool = False
    usage: TokenUsage = Field(default_factory=TokenUsage)
    raw_responses: list[str] = Field(default_factory=list)
    unexpected_field_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    error: str | None = None
    revision: str = "v1"
    manual_minutes: float | None = Field(default=None, ge=0.0)
    human_passed: bool | None = None


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=f"{path.name}.", suffix=".tmp", delete=False
    ) as handle:
        handle.write(text)
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f"{path.name}.", suffix=".tmp", delete=False) as handle:
        handle.write(payload)
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_write_json(path: Path, payload: object) -> None:
    if isinstance(payload, BaseModel):
        text = payload.model_dump_json(indent=2) + "\n"
    else:
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    atomic_write_text(path, text)


class RunStore:
    def __init__(self, root: Path | None = None):
        self.root = root or Path.cwd() / "runs"

    def _directory(self, run_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
            raise ValueError("run_id 含有非法字符")
        return self.root / run_id

    def create(self, request: str, base_url: str, model: str, secrets: list[str] | None = None) -> RunRecord:
        if not request.strip():
            raise ValueError("需求不能为空")
        if not base_url.strip() or not model.strip():
            raise ValueError("Base URL 和模型名不能为空")
        now = utc_now()
        run_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}-{uuid4().hex[:6]}"
        record = RunRecord(
            run_id=run_id,
            created_at=now,
            updated_at=now,
            request=request,
            base_url=base_url,
            model=model,
        )
        self.save(record, secrets=secrets)
        return record

    def save(self, record: RunRecord, secrets: list[str] | None = None) -> None:
        secret_values = secrets or []
        safe = record.model_copy(deep=True)
        safe.request = redact_secrets(safe.request, secret_values)
        safe.raw_responses = [redact_secrets(item, secret_values) for item in safe.raw_responses]
        if safe.error:
            safe.error = redact_secrets(safe.error, secret_values)
        safe.updated_at = utc_now()
        directory = self._directory(safe.run_id)

        def write_json(name: str, payload: object) -> None:
            if isinstance(payload, BaseModel):
                text = payload.model_dump_json(indent=2) + "\n"
            else:
                text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
            atomic_write_text(directory / name, redact_secrets(text, secret_values))

        atomic_write_text(directory / "request.md", safe.request.rstrip() + "\n")
        write_json("run.json", safe)
        write_json("result.json", safe.result)
        write_json("spec.json", safe.result)
        write_json("validation.json", safe.validation)
        write_json("raw.json", safe.raw_responses)
        if safe.result:
            atomic_write_text(directory / "spec.md", redact_secrets(render_spec(safe.result.spec), secret_values))
            atomic_write_text(directory / "tasks.md", redact_secrets(render_tasks(safe.result), secret_values))
        else:
            atomic_write_text(directory / "spec.md", "# 规格\n\n尚未生成。\n")
            atomic_write_text(directory / "tasks.md", "# 任务契约\n\n尚未生成。\n")

    def _task_file(self, run_id: str, task_id: str, folder: str, suffix: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", task_id):
            raise ValueError("task_id 含有非法字符")
        return self._directory(run_id) / folder / f"{task_id}{suffix}"

    def save_execution(self, run_id: str, record: ExecutionRecord, secrets: list[str] | None = None) -> None:
        atomic_write_text(
            self._directory(run_id) / "execution.json",
            redact_secrets(record.model_dump_json(indent=2) + "\n", secrets or []),
        )

    def load_execution(self, run_id: str) -> ExecutionRecord | None:
        path = self._directory(run_id) / "execution.json"
        return ExecutionRecord.model_validate_json(path.read_text(encoding="utf-8")) if path.is_file() else None

    def save_merge_report(self, run_id: str, report: MergeReport, secrets: list[str] | None = None) -> None:
        atomic_write_text(
            self._directory(run_id) / "merge_report.json",
            redact_secrets(report.model_dump_json(indent=2) + "\n", secrets or []),
        )

    def load_merge_report(self, run_id: str) -> MergeReport | None:
        path = self._directory(run_id) / "merge_report.json"
        return MergeReport.model_validate_json(path.read_text(encoding="utf-8")) if path.is_file() else None

    def save_patch(self, run_id: str, task_id: str, payload: bytes) -> None:
        atomic_write_bytes(self._task_file(run_id, task_id, "patches", ".patch"), payload)

    def read_patch(self, run_id: str, task_id: str) -> bytes:
        return self._task_file(run_id, task_id, "patches", ".patch").read_bytes()

    def save_log(self, run_id: str, task_id: str, stream: str, content: str, secrets: list[str] | None = None) -> None:
        if stream not in {"stdout", "stderr"}:
            raise ValueError("log stream 必须是 stdout 或 stderr")
        atomic_write_text(
            self._task_file(run_id, task_id, "logs", f".{stream}.log"),
            redact_secrets(content, secrets or []),
        )

    def read_log(self, run_id: str, task_id: str, stream: str) -> str:
        if stream not in {"stdout", "stderr"}:
            raise ValueError("log stream 必须是 stdout 或 stderr")
        return self._task_file(run_id, task_id, "logs", f".{stream}.log").read_text(encoding="utf-8")

    def load_run(self, run_id: str) -> RunRecord:
        path = self._directory(run_id) / "run.json"
        return RunRecord.model_validate_json(path.read_text(encoding="utf-8"))

    def list_runs(self) -> list[RunRecord]:
        if not self.root.is_dir():
            return []
        records = [self.load_run(path.parent.name) for path in self.root.glob("*/run.json")]
        return sorted(records, key=lambda item: item.created_at, reverse=True)

    def validate_edit(self, run_id: str) -> ValidationReport:
        record = self.load_run(run_id)
        path = self._directory(run_id) / "result.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        report, result = validate_planning_payload(payload)
        record.result = result
        record.validation = report
        self.save(record)
        return report
