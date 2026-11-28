import csv
import json
from pathlib import Path
from statistics import mean, median
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .models import PlanningStatus, ProbeResult, TokenUsage
from .planner import PlanningFailed, plan_requirement
from .probe import probe_provider
from .provider import ProviderClient, ProviderSettings
from .render import render_spec, render_tasks
from .store import RunRecord, RunStore, atomic_write_text, utc_now


class EvalCase(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str = Field(pattern=r"^E[0-9]{2}$")
    category: str = Field(min_length=1, max_length=50)
    request: str = Field(min_length=1, max_length=4000)
    expected_status: PlanningStatus
    required_terms: list[str] = Field(default_factory=list, max_length=10)
    review_notes: str = Field(default="", max_length=1000)
    expected_task_type: str | None = Field(default=None, max_length=50)
    expect_clarification: bool | None = None


class EvalSuite(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    schema_version: Literal["1.0", "2.0"]
    rubric_version: str = "1.0"
    name: str = Field(min_length=1, max_length=200)
    review_guide: list[str] = Field(default_factory=list, max_length=20)
    cases: list[EvalCase] = Field(min_length=1, max_length=32)


CSV_FIELDS = [
    "case_id",
    "category",
    "expected_status",
    "actual_status",
    "first_attempt_passed",
    "automatic_passed",
    "attempts",
    "unexpected_field_rate",
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "token_cost",
    "structural_pass",
    "semantic_pass",
    "execution_pass",
    "manual_minutes",
    "human_passed",
    "run_id",
    "error",
]


def load_suite(path: Path) -> EvalSuite:
    try:
        suite = EvalSuite.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise ValueError(f"eval 用例集无法读取或格式无效：{error}") from error
    identifiers = [case.id for case in suite.cases]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("eval 用例编号不能重复")
    return suite


def token_cost(usage: TokenUsage, settings: ProviderSettings) -> float | str:
    if usage.input_tokens is None or usage.output_tokens is None:
        return "unknown"
    return (
        usage.input_tokens / 1_000_000 * settings.input_price_per_million
        + usage.output_tokens / 1_000_000 * settings.output_price_per_million
    )


def _usage_value(value: int | None) -> int | str:
    return "unknown" if value is None else value


def evaluate_record(case: EvalCase, record: RunRecord, settings: ProviderSettings) -> dict:
    actual_status = record.result.status if record.result else "error"
    valid = bool(record.validation and record.validation.valid and record.result)
    rendered = ""
    if record.result:
        rendered = render_spec(record.result.spec) + "\n" + render_tasks(record.result)
    terms_match = all(term in rendered for term in case.required_terms)
    automatic = valid and actual_status == case.expected_status and terms_match
    return {
        "case_id": case.id,
        "category": case.category,
        "expected_status": case.expected_status,
        "actual_status": actual_status,
        "first_attempt_passed": automatic and record.attempts == 1,
        "automatic_passed": automatic,
        "attempts": record.attempts,
        "unexpected_field_rate": record.unexpected_field_rate,
        "input_tokens": _usage_value(record.usage.input_tokens),
        "output_tokens": _usage_value(record.usage.output_tokens),
        "total_tokens": _usage_value(record.usage.total_tokens),
        "token_cost": token_cost(record.usage, settings),
        "structural_pass": "unknown",
        "semantic_pass": "unknown",
        "execution_pass": "unknown",
        "manual_minutes": "",
        "human_passed": "",
        "run_id": record.run_id,
        "error": record.error or "",
    }


def _csv_safe(value):
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _write_csv(path: Path, rows: list[dict]) -> None:
    lines: list[str] = []
    from io import StringIO

    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _csv_safe(row.get(key, "")) for key in CSV_FIELDS})
    lines.append(buffer.getvalue())
    atomic_write_text(path, "".join(lines))


def _previous_reviews(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not {"case_id", "manual_minutes", "human_passed"}.issubset(reader.fieldnames):
            return {}
        return {
            row["case_id"]: {
                "manual_minutes": row.get("manual_minutes", ""),
                "human_passed": row.get("human_passed", ""),
            }
            for row in reader
            if row.get("case_id")
        }


def _total_cost(values: list[float | str]) -> float | str:
    if any(value == "unknown" for value in values):
        return "unknown"
    return sum(values)


def _total_tokens(rows: list[dict], field: str) -> int | str:
    values = [row[field] for row in rows]
    if any(value == "unknown" for value in values):
        return "unknown"
    return sum(values)


def compare_runs(runs_dir: Path, run_a: str, run_b: str) -> dict:
    store = RunStore(runs_dir)
    first = store.load_run(run_a)
    second = store.load_run(run_b)
    if first.request.strip() != second.request.strip():
        raise ValueError("只能比较同一需求的 run")

    def metrics(record: RunRecord) -> dict:
        path = runs_dir / record.run_id / "metrics.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"run_id": record.run_id, "tasks": []}

    return {
        "same_requirement": True,
        "run_a": metrics(first),
        "run_b": metrics(second),
    }


def compare_many_runs(runs_dir: Path, run_ids: list[str]) -> dict:
    if not run_ids:
        raise ValueError("至少需要一个 run")
    store = RunStore(runs_dir)
    records = [store.load_run(run_id) for run_id in run_ids]
    if len({record.request.strip() for record in records}) != 1:
        raise ValueError("只能比较同一需求的 run")
    runs = []
    for record in records:
        path = runs_dir / record.run_id / "metrics.json"
        runs.append(json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"run_id": record.run_id, "tasks": []})
    return {"same_requirement": True, "runs": runs, "aggregate": aggregate_runs(runs_dir, run_ids)}


def aggregate_runs(runs_dir: Path, run_ids: list[str]) -> dict:
    tasks = []
    fake_only = True
    for run_id in run_ids:
        path = runs_dir / run_id / "metrics.json"
        if not path.is_file():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        fake_only = fake_only and payload.get("agent_type") == "fake"
        tasks.extend(payload.get("tasks", []))
    count = len(tasks)
    distribution = {state: 0 for state in ("NOT_RUN", "PASSED", "FAILED", "ERROR")}
    for task in tasks:
        state = task.get("validation_status", "NOT_RUN")
        if state in distribution:
            distribution[state] += 1
    minutes = [task["human_edit_minutes"] for task in tasks if isinstance(task.get("human_edit_minutes"), (int, float))]
    return {
        "run_count": len(run_ids),
        "task_count": count,
        "scope_violation_rate": sum(bool(task.get("scope_violation")) for task in tasks) / count if count else 0.0,
        "merge_conflict_rate": sum(bool(task.get("merge_conflict")) for task in tasks) / count if count else 0.0,
        "structural_drift_rate": sum(bool(task.get("structural_drift")) for task in tasks) / count if count else 0.0,
        "intent_review_rate": sum(bool(task.get("intent_review_required")) for task in tasks) / count if count else 0.0,
        "validation_distribution": distribution,
        "human_edit_minutes_mean": mean(minutes) if minutes else "unknown",
        "human_edit_minutes_median": median(minutes) if minutes else "unknown",
        "human_edit_minutes_count": len(minutes),
        "fake_only": fake_only,
        "execution_pass_rate": sum(bool(task.get("execution_pass")) for task in tasks) / count if count and not fake_only else "unknown",
        "small_sample_notice": "小样本不下统计显著性结论" if len(run_ids) < 10 or count < 30 else "样本量仍未自动证明统计显著性",
    }


def run_eval(
    suite_path: Path,
    output_dir: Path,
    settings: ProviderSettings,
    probe_result: ProbeResult | None = None,
) -> dict:
    suite = load_suite(suite_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "results.csv"
    previous = _previous_reviews(csv_path)
    probe = probe_result
    if probe is None:
        with ProviderClient(settings) as client:
            probe = probe_provider(client)

    rows: list[dict] = []
    for case in suite.cases:
        store = RunStore(output_dir / "cases" / case.id)
        try:
            record = plan_requirement(case.request, settings, store, probe_result=probe)
        except PlanningFailed as error:
            record = error.record
        row = evaluate_record(case, record, settings)
        row.update(previous.get(case.id, {}))
        rows.append(row)
        _write_csv(csv_path, rows)

    costs = [row["token_cost"] for row in rows]
    probe_cost = token_cost(probe.usage, settings)
    summary = {
        "created_at": utc_now(),
        "suite": suite.name,
        "suite_revision": suite.schema_version,
        "model": settings.model,
        "mode": probe.mode,
        "probe_calls": probe.probe_calls,
        "cases": len(rows),
        "automatic_passed": sum(bool(row["automatic_passed"]) for row in rows),
        "first_attempt_passed": sum(bool(row["first_attempt_passed"]) for row in rows),
        "first_pass_rate": round(sum(bool(row["first_attempt_passed"]) for row in rows) / len(rows), 4),
        "automatic_pass_rate": round(sum(bool(row["automatic_passed"]) for row in rows) / len(rows), 4),
        "token_cost_unknown_cases": sum(value == "unknown" for value in costs),
        "case_token_cost": _total_cost(costs),
        "probe_token_cost": probe_cost,
        "total_token_cost": _total_cost(costs + [probe_cost]),
        "total_input_tokens": _total_tokens(rows, "input_tokens"),
        "total_output_tokens": _total_tokens(rows, "output_tokens"),
    }
    atomic_write_text(
        output_dir / "summary.json",
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
    )
    return summary


if __name__ == "__main__":
    raise SystemExit("请使用 python -m agentmanager eval run")
