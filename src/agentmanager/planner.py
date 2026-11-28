import json

from .models import TokenUsage
from .probe import probe_provider
from .provider import ProviderClient, ProviderError, ProviderSettings, redact_secrets
from .schema import planning_json_schema
from .skills import SkillCatalog
from .store import RunRecord, RunStore
from .validator import (
    ValidationIssue,
    ValidationReport,
    error_feedback,
    unexpected_field_rate,
    validate_planning_payload,
)


class PlanningFailed(RuntimeError):
    def __init__(self, message: str, record: RunRecord):
        super().__init__(message)
        self.record = record


SYSTEM_MESSAGE = {
    "role": "system",
    "content": "你是 AgentManager 的需求规划器。只使用用户消息提供的 Skill、需求和契约；不得执行命令或访问文件。",
}


def _combined_usage(values: list[TokenUsage]) -> TokenUsage:
    def total(name: str) -> int | None:
        amounts = [getattr(value, name) for value in values]
        if not amounts or any(amount is None for amount in amounts):
            return None
        return sum(amounts)

    return TokenUsage(
        input_tokens=total("input_tokens"),
        output_tokens=total("output_tokens"),
        total_tokens=total("total_tokens"),
    )


def _initial_messages(request: str, skill_body: str, schema: str) -> list[dict]:
    content = (
        f"# 规划 Skill\n{skill_body}\n\n"
        f"# 用户需求\n{request}\n\n"
        f"# 输出契约 JSON Schema\n```json\n{json.dumps(schema, ensure_ascii=False, indent=2)}\n```\n\n"
        "请只返回该 schema 对应的 JSON 对象，不要返回 Markdown 或额外说明。"
    )
    return [dict(SYSTEM_MESSAGE), {"role": "user", "content": content}]


def _repair_messages(
    messages: list[dict],
    repair_body: str,
    feedback: str,
    previous_output: str | None,
) -> list[dict]:
    updated = [dict(message) for message in messages]
    if previous_output:
        updated.append({"role": "assistant", "content": previous_output[:12000]})
    updated.append(
        {
            "role": "user",
            "content": (
                f"# 有界修复 Skill\n{repair_body}\n\n"
                f"# 上轮校验错误\n{feedback}\n\n"
                "只修复这些问题并重新返回完整 JSON 对象。不得删除任务来规避错误，不得改变用户需求。"
            ),
        }
    )
    return updated


def plan_requirement(
    request: str,
    settings: ProviderSettings,
    store: RunStore | None = None,
    catalog: SkillCatalog | None = None,
    probe_result=None,
    revision: str = "v1",
) -> RunRecord:
    run_store = store or RunStore()
    skills = catalog or SkillCatalog()
    secret = settings.api_key.get_secret_value()
    secrets = [secret]
    record = run_store.create(request, settings.base_url, settings.model, secrets=secrets)
    record.revision = revision
    usages: list[TokenUsage] = []

    try:
        with ProviderClient(settings) as client:
            try:
                probe = probe_result or probe_provider(client)
            except ProviderError as error:
                record.error = redact_secrets(f"能力探测失败：{error.kind}：{error}", secrets)
                run_store.save(record, secrets=secrets)
                raise PlanningFailed(record.error, record) from error
            record.probe = probe
            record.mode = probe.mode
            usages.append(probe.usage)
            run_store.save(record, secrets=secrets)

            skills.metadata("requirement-to-contract")
            messages = _initial_messages(
                request,
                skills.load_body("requirement-to-contract"),
                planning_json_schema(),
            )
            repair_body: str | None = None

            for attempt in range(1, 4):
                record.attempts = attempt
                try:
                    response = client.complete(messages, record.mode, planning_json_schema())
                except ProviderError as error:
                    if error.kind != "invalid_response":
                        record.error = redact_secrets(f"模型请求失败：{error.kind}：{error}", secrets)
                        run_store.save(record, secrets=secrets)
                        raise PlanningFailed(record.error, record) from error
                    if error.raw_text:
                        record.raw_responses.append(error.raw_text)
                    if error.usage:
                        usages.append(error.usage)
                    report = ValidationReport(
                        valid=False,
                        issues=[ValidationIssue(code="invalid_response", path="$", message=str(error))],
                    )
                    parsed: object = {}
                    previous_output = None
                else:
                    record.raw_responses.append(response.raw_text)
                    usages.append(response.usage)
                    report, result = validate_planning_payload(response.parsed)
                    parsed = response.parsed
                    previous_output = response.output_text

                record.validation = report
                record.unexpected_field_rate = max(
                    record.unexpected_field_rate,
                    unexpected_field_rate(parsed),
                )
                record.usage = _combined_usage(usages)

                if report.valid:
                    record.result = result
                    run_store.save(record, secrets=secrets)
                    return record

                record.first_attempt_failed = True
                if attempt == 3:
                    record.repair_failed = True
                    record.error = "规划输出连续三次未通过 schema 或语义校验"
                    run_store.save(record, secrets=secrets)
                    raise PlanningFailed(record.error, record)

                if repair_body is None:
                    skills.metadata("bounded-repair")
                    repair_body = skills.load_body("bounded-repair")
                messages = _repair_messages(
                    messages,
                    repair_body,
                    error_feedback(report),
                    previous_output,
                )
                run_store.save(record, secrets=secrets)

    except PlanningFailed:
        raise
    except Exception as error:
        record.error = redact_secrets(f"规划流程失败：{error}", secrets)
        run_store.save(record, secrets=secrets)
        raise PlanningFailed(record.error, record) from error

    raise AssertionError("不可达")
