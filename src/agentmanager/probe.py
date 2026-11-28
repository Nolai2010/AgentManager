from .models import ProbeResult, TokenUsage
from .provider import ProviderClient, ProviderError, ProviderResponse


PROBE_SCHEMA = {
    "type": "object",
    "properties": {"status": {"type": "string", "enum": ["ok"]}},
    "required": ["status"],
    "additionalProperties": False,
}
PROBE_MESSAGES = [{"role": "user", "content": "返回能力探测对象。"}]
DEGRADABLE_ERRORS = {"unsupported_format", "invalid_response"}


def _valid_probe(response: ProviderResponse) -> bool:
    return response.parsed == {"status": "ok"}


def _usage(responses: list[ProviderResponse], calls: int) -> TokenUsage:
    if calls != len(responses):
        return TokenUsage()

    def total(name: str) -> int | None:
        values = [getattr(response.usage, name) for response in responses]
        if not values or any(value is None for value in values):
            return None
        return sum(values)

    return TokenUsage(
        input_tokens=total("input_tokens"),
        output_tokens=total("output_tokens"),
        total_tokens=total("total_tokens"),
    )


def probe_provider(client: ProviderClient) -> ProbeResult:
    responses: list[ProviderResponse] = []
    calls = 0
    strict_failure = ""
    try:
        calls += 1
        strict_response = client.complete(PROBE_MESSAGES, "STRICT_SCHEMA", PROBE_SCHEMA)
        responses.append(strict_response)
        if _valid_probe(strict_response):
            return ProbeResult(
                mode="STRICT_SCHEMA",
                json_schema_supported=True,
                strict_supported=True,
                evidence="严格 JSON Schema 探测返回合规对象",
                probe_calls=calls,
                usage=_usage(responses, calls),
            )
        strict_failure = "strict_output_mismatch"
    except ProviderError as error:
        if error.kind not in DEGRADABLE_ERRORS:
            raise
        strict_failure = error.kind

    try:
        calls += 1
        schema_response = client.complete(PROBE_MESSAGES, "JSON_SCHEMA", PROBE_SCHEMA)
        responses.append(schema_response)
    except ProviderError as error:
        if error.kind not in DEGRADABLE_ERRORS:
            raise
        return ProbeResult(
            mode="VALIDATOR_RETRY",
            json_schema_supported=False,
            strict_supported=False,
            evidence=f"严格探测失败：{strict_failure}；普通 schema 探测失败：{error.kind}",
            probe_calls=calls,
            usage=_usage(responses, calls),
        )

    if _valid_probe(schema_response):
        return ProbeResult(
            mode="JSON_SCHEMA",
            json_schema_supported=True,
            strict_supported=False,
            evidence=f"严格探测失败：{strict_failure}；普通 JSON Schema 探测通过",
            probe_calls=calls,
            usage=_usage(responses, calls),
        )
    return ProbeResult(
        mode="VALIDATOR_RETRY",
        json_schema_supported=False,
        strict_supported=False,
        evidence="普通 JSON Schema 探测返回对象不符合契约",
        probe_calls=calls,
        usage=_usage(responses, calls),
    )
