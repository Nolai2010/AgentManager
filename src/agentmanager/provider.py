import base64
import json
import re
from typing import Literal
from urllib.parse import quote, urlsplit, urlunsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .models import OutputMode, TokenUsage


class ProviderSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    base_url: str = Field(min_length=1, max_length=1000)
    api_key: SecretStr = Field(min_length=1, max_length=2000)
    model: str = Field(min_length=1, max_length=200)
    input_price_per_million: float = Field(default=0.0, ge=0.0)
    output_price_per_million: float = Field(default=0.0, ge=0.0)
    remember_key: bool = False


class ProviderResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    raw_text: str
    output_text: str
    parsed: dict
    usage: TokenUsage
    response_id: str | None = None
    model: str | None = None


class ProviderError(RuntimeError):
    def __init__(self, kind: str, message: str, raw_text: str | None = None, usage: TokenUsage | None = None):
        super().__init__(message)
        self.kind = kind
        self.raw_text = raw_text
        self.usage = usage


class EgressBlockedError(ProviderError):
    def __init__(self):
        super().__init__("egress_blocked", "请求目标不在配置的 Base URL 白名单内")


def endpoint_url(base_url: str) -> str:
    if not base_url or base_url != base_url.strip():
        raise ValueError("Base URL 不能为空或包含首尾空白")
    parts = urlsplit(base_url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("Base URL 必须使用 http 或 https 并包含主机名")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Base URL 不能包含用户信息")
    if parts.query or parts.fragment:
        raise ValueError("Base URL 不能包含查询参数或片段")
    try:
        parts.port
    except ValueError as error:
        raise ValueError("Base URL 端口无效") from error
    path = parts.path.rstrip("/") + "/chat/completions"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _origin(url: str) -> tuple[str, str, int]:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    default_port = 443 if scheme == "https" else 80
    return scheme, (parts.hostname or "").lower(), parts.port or default_port


class OriginGuardTransport(httpx.BaseTransport):
    def __init__(self, allowed_origin: tuple[str, str, int]):
        self.allowed_origin = allowed_origin
        self._transport = httpx.HTTPTransport(retries=0)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if _origin(str(request.url)) != self.allowed_origin:
            raise EgressBlockedError()
        return self._transport.handle_request(request)

    def close(self) -> None:
        self._transport.close()


def _secret_variants(secret: str) -> list[str]:
    variants = [secret, quote(secret, safe=""), base64.b64encode(secret.encode("utf-8")).decode("ascii")]
    return list(dict.fromkeys(variants))


def redact_secrets(text: str, secrets: list[str]) -> str:
    redacted = text
    for secret in sorted((item for item in secrets if item), key=len, reverse=True):
        for variant in _secret_variants(secret):
            redacted = redacted.replace(variant, "[REDACTED]")
        if len(secret) >= 8:
            pattern = r"\s*".join(re.escape(char) for char in secret)
            redacted = re.sub(pattern, "[REDACTED]", redacted)
    return redacted


def redact_bytes(payload: bytes, secrets: list[str]) -> bytes:
    redacted = payload
    for secret in sorted((item for item in secrets if item), key=len, reverse=True):
        for variant in _secret_variants(secret):
            redacted = redacted.replace(variant.encode("utf-8"), b"[REDACTED]")
        if len(secret) >= 8:
            pattern = rb"\s*".join(re.escape(bytes([char])) for char in secret.encode("utf-8"))
            redacted = re.sub(pattern, b"[REDACTED]", redacted)
    return redacted


def _response_text(response: httpx.Response) -> str:
    return response.content.decode("utf-8", errors="replace")


def _is_format_error(response: httpx.Response) -> bool:
    try:
        payload = json.loads(_response_text(response))
        message = payload.get("error", {}).get("message", "") if isinstance(payload, dict) else ""
    except ValueError:
        message = _response_text(response)
    normalized = str(message).casefold()
    return any(term in normalized for term in ("response_format", "json_schema", "structured output", "strict"))


def _error_message(response: httpx.Response) -> str:
    try:
        payload = json.loads(_response_text(response))
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict) and error.get("message"):
                return str(error["message"])[:500]
    except ValueError:
        pass
    return _response_text(response)[:500]


def _usage(payload: dict) -> TokenUsage:
    usage = payload.get("usage")
    if not isinstance(usage, dict):
        return TokenUsage()

    def number(name: str) -> int | None:
        value = usage.get(name)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            return value
        return None

    return TokenUsage(
        input_tokens=number("prompt_tokens"),
        output_tokens=number("completion_tokens"),
        total_tokens=number("total_tokens"),
    )


class ProviderClient:
    def __init__(self, settings: ProviderSettings):
        self.settings = settings
        self.endpoint = endpoint_url(settings.base_url)
        self._transport = OriginGuardTransport(_origin(self.endpoint))
        self._http = httpx.Client(
            transport=self._transport,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(60.0, connect=10.0),
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()

    def close(self) -> None:
        self._http.close()

    def complete(
        self,
        messages: list[dict],
        mode: OutputMode,
        schema: dict,
    ) -> ProviderResponse:
        if mode not in {"STRICT_SCHEMA", "JSON_SCHEMA", "VALIDATOR_RETRY"}:
            raise ValueError(f"未知输出档位：{mode}")
        body: dict = {
            "model": self.settings.model,
            "messages": messages,
            "temperature": 0,
            "stream": False,
        }
        if mode == "STRICT_SCHEMA":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "planning_result", "strict": True, "schema": schema},
            }
        elif mode == "JSON_SCHEMA":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "planning_result", "schema": schema},
            }

        secret = self.settings.api_key.get_secret_value()
        try:
            response = self._http.post(
                self.endpoint,
                json=body,
                headers={"Authorization": f"Bearer {secret}"},
            )
        except httpx.HTTPError as error:
            raise ProviderError("network", "模型服务网络请求失败") from error

        if not 200 <= response.status_code < 300:
            message = redact_secrets(_error_message(response), [secret])
            if response.status_code in {401, 403}:
                kind: Literal["authentication"] = "authentication"
            elif response.status_code == 429:
                kind = "rate_limit"
            elif response.status_code in {400, 404, 422} and _is_format_error(response):
                kind = "unsupported_format"
            elif response.status_code >= 500:
                kind = "server_error"
            else:
                kind = "http_error"
            raise ProviderError(kind, f"模型服务返回 HTTP {response.status_code}：{message}")

        raw_text = redact_secrets(_response_text(response), [secret])
        try:
            payload = json.loads(_response_text(response))
        except ValueError as error:
            raise ProviderError("invalid_response", "模型服务未返回 JSON", raw_text=raw_text) from error
        if not isinstance(payload, dict):
            raise ProviderError("invalid_response", "模型响应必须是 JSON 对象", raw_text=raw_text)

        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ProviderError(
                "invalid_response", "模型响应缺少 choices", raw_text=raw_text, usage=_usage(payload)
            )
        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise ProviderError(
                "invalid_response", "模型响应缺少 message", raw_text=raw_text, usage=_usage(payload)
            )
        content = message.get("content")
        if isinstance(content, str):
            output_text = content
        elif isinstance(content, list):
            output_text = "".join(
                str(part.get("text", ""))
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
        else:
            raise ProviderError(
                "invalid_response", "模型响应缺少文本内容", raw_text=raw_text, usage=_usage(payload)
            )
        if not output_text.strip():
            raise ProviderError(
                "invalid_response", "模型响应文本为空", raw_text=raw_text, usage=_usage(payload)
            )
        try:
            parsed = json.loads(output_text)
        except ValueError as error:
            raise ProviderError(
                "invalid_response", "模型响应文本不是 JSON", raw_text=raw_text, usage=_usage(payload)
            ) from error
        if not isinstance(parsed, dict):
            raise ProviderError(
                "invalid_response", "模型输出必须是 JSON 对象", raw_text=raw_text, usage=_usage(payload)
            )

        return ProviderResponse(
            raw_text=raw_text,
            output_text=redact_secrets(output_text, [secret]),
            parsed=parsed,
            usage=_usage(payload),
            response_id=payload.get("id") if isinstance(payload.get("id"), str) else None,
            model=payload.get("model") if isinstance(payload.get("model"), str) else None,
        )
