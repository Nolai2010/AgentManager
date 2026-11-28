import json
import os
import unittest
from unittest.mock import patch

import httpx

from agentmanager.provider import (
    EgressBlockedError,
    ProviderClient,
    ProviderError,
    ProviderSettings,
    endpoint_url,
    redact_secrets,
)
from fake_provider import FakeProvider


def response_payload(content='{"ok": true}', usage=None):
    return {
        "id": "response-1",
        "model": "test-model",
        "choices": [{"message": {"content": content}}],
        "usage": usage
        or {
            "prompt_tokens": 11,
            "completion_tokens": 7,
            "total_tokens": 18,
        },
    }


class ProviderTests(unittest.TestCase):
    def settings(self, base_url):
        return ProviderSettings(base_url=base_url, api_key="secret-key", model="test-model")

    def test_endpoint_appends_chat_completions(self):
        self.assertEqual(
            endpoint_url("https://example.com/v1/"),
            "https://example.com/v1/chat/completions",
        )

    def test_endpoint_rejects_credentials_query_fragment_and_other_schemes(self):
        for value in (
            "https://user:pass@example.com/v1",
            "https://example.com/v1?token=abc",
            "https://example.com/v1#part",
            "file:///tmp/provider",
            "not-a-url",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                endpoint_url(value)

    def test_strict_request_uses_named_json_schema(self):
        with FakeProvider([(200, response_payload())]) as server:
            with ProviderClient(self.settings(server.base_url)) as client:
                result = client.complete([{"role": "user", "content": "需求"}], "STRICT_SCHEMA", {"type": "object"})
            request = server.requests[0]
            self.assertEqual(request["path"], "/v1/chat/completions")
            self.assertEqual(request["headers"]["Authorization"], "Bearer secret-key")
            self.assertEqual(request["body"]["model"], "test-model")
            self.assertTrue(request["body"]["response_format"]["json_schema"]["strict"])
            self.assertEqual(result.parsed, {"ok": True})
            self.assertEqual(result.usage.input_tokens, 11)
            self.assertEqual(result.usage.output_tokens, 7)

    def test_schema_request_omits_strict_flag(self):
        with FakeProvider([(200, response_payload())]) as server:
            with ProviderClient(self.settings(server.base_url)) as client:
                client.complete([], "JSON_SCHEMA", {"type": "object"})
            json_schema = server.requests[0]["body"]["response_format"]["json_schema"]
            self.assertNotIn("strict", json_schema)

    def test_validator_mode_does_not_send_response_format(self):
        with FakeProvider([(200, response_payload())]) as server:
            with ProviderClient(self.settings(server.base_url)) as client:
                client.complete([], "VALIDATOR_RETRY", {"type": "object"})
            self.assertNotIn("response_format", server.requests[0]["body"])

    def test_auth_error_is_not_unsupported_and_does_not_leak_key(self):
        payload = {"error": {"message": "bad key secret-key"}}
        with FakeProvider([(401, payload)]) as server:
            with ProviderClient(self.settings(server.base_url)) as client:
                with self.assertRaises(ProviderError) as caught:
                    client.complete([], "STRICT_SCHEMA", {})
            self.assertEqual(caught.exception.kind, "authentication")
            self.assertNotIn("secret-key", str(caught.exception))

    def test_format_error_is_classified(self):
        payload = {"error": {"message": "response_format json_schema strict unsupported"}}
        with FakeProvider([(400, payload)]) as server:
            with ProviderClient(self.settings(server.base_url)) as client:
                with self.assertRaises(ProviderError) as caught:
                    client.complete([], "STRICT_SCHEMA", {})
            self.assertEqual(caught.exception.kind, "unsupported_format")

    def test_invalid_json_response_is_rejected(self):
        with FakeProvider([(200, {"unexpected": True})]) as server:
            with ProviderClient(self.settings(server.base_url)) as client:
                with self.assertRaises(ProviderError) as caught:
                    client.complete([], "STRICT_SCHEMA", {})
            self.assertEqual(caught.exception.kind, "invalid_response")

    def test_redirect_is_not_followed(self):
        with FakeProvider([(302, {})]) as server:
            with ProviderClient(self.settings(server.base_url)) as client:
                with self.assertRaises(ProviderError) as caught:
                    client.complete([], "STRICT_SCHEMA", {})
            self.assertEqual(len(server.requests), 1)
            self.assertEqual(caught.exception.kind, "http_error")

    def test_origin_guard_blocks_a_second_real_server(self):
        with FakeProvider() as allowed, FakeProvider() as denied:
            with ProviderClient(self.settings(allowed.base_url)) as client:
                with self.assertRaises(EgressBlockedError):
                    client._http.post(f"{denied.base_url}/escape", json={})
            self.assertEqual(denied.requests, [])

    def test_environment_proxy_is_not_used(self):
        with FakeProvider([(200, response_payload())]) as allowed, FakeProvider() as proxy:
            with patch.dict(os.environ, {"HTTP_PROXY": proxy.base_url, "HTTPS_PROXY": proxy.base_url}):
                with ProviderClient(self.settings(allowed.base_url)) as client:
                    client.complete([], "STRICT_SCHEMA", {})
            self.assertEqual(len(allowed.requests), 1)
            self.assertEqual(proxy.requests, [])

    def test_content_parts_are_supported(self):
        payload = response_payload()
        payload["choices"][0]["message"]["content"] = [{"type": "text", "text": '{"ok": true}'}]
        with FakeProvider([(200, payload)]) as server:
            with ProviderClient(self.settings(server.base_url)) as client:
                result = client.complete([], "STRICT_SCHEMA", {})
            self.assertEqual(result.parsed, {"ok": True})

    def test_json_response_is_decoded_as_utf8_despite_guessed_encoding(self):
        payload = response_payload('{"文本": "中文"}')
        response = httpx.Response(
            200,
            content=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        response.encoding = "gbk"
        with ProviderClient(self.settings("http://127.0.0.1:1/v1")) as client:
            with patch.object(client._http, "post", return_value=response):
                result = client.complete([], "STRICT_SCHEMA", {})
        self.assertEqual(result.parsed, {"文本": "中文"})
        self.assertIn("中文", result.raw_text)

    def test_invalid_json_error_preserves_redacted_raw_response(self):
        payload = {"choices": [{"message": {"content": "not json secret-key"}}]}
        with FakeProvider([(200, payload)]) as server:
            with ProviderClient(self.settings(server.base_url)) as client:
                with self.assertRaises(ProviderError) as caught:
                    client.complete([], "STRICT_SCHEMA", {})
            self.assertIn("not json", caught.exception.raw_text)
            self.assertNotIn("secret-key", caught.exception.raw_text)

    def test_redaction_replaces_all_known_secrets(self):
        self.assertEqual(redact_secrets("a secret-key b", ["secret-key"]), "a [REDACTED] b")
        self.assertEqual(redact_secrets("{}", ["secret-key"]), "{}")

    def test_redaction_handles_split_secrets_and_tracebacks(self):
        secret = "sk-split-secret"
        stack = f"Traceback:\n  value = '{secret[:5]} {secret[5:]}'\nRuntimeError: {secret}"
        redacted = redact_secrets(stack, [secret])
        self.assertNotIn(secret[:5], redacted)
        self.assertNotIn(secret[5:], redacted)
        self.assertIn("[REDACTED]", redacted)

    def test_provider_compatibility_matrix(self):
        cases = [
            (200, response_payload('{"ok":'), "invalid_response"),
            (200, response_payload(""), "invalid_response"),
            (200, {"choices": [{"message": {"content": '{"ok": true}'}}]}, None),
            (200, response_payload('{"nested": [1, {"x": true}]}', usage=None), None),
            (403, {"error": {"message": "forbidden"}}, "authentication"),
            (429, {"error": {"message": "slow down"}}, "rate_limit"),
        ]
        for status, payload, expected in cases:
            with self.subTest(status=status, payload=payload):
                with FakeProvider([(status, payload)]) as server:
                    with ProviderClient(self.settings(server.base_url)) as client:
                        if expected is None:
                            result = client.complete([], "STRICT_SCHEMA", {})
                            self.assertIsInstance(result.parsed, dict)
                            if "usage" not in payload:
                                self.assertIsNone(result.usage.input_tokens)
                        else:
                            with self.assertRaises(ProviderError) as caught:
                                client.complete([], "STRICT_SCHEMA", {})
                            self.assertEqual(caught.exception.kind, expected)

    def test_provider_timeout_is_network_error(self):
        with ProviderClient(self.settings("http://127.0.0.1:1/v1")) as client:
            with patch.object(client._http, "post", side_effect=httpx.ReadTimeout("timeout")):
                with self.assertRaises(ProviderError) as caught:
                    client.complete([], "STRICT_SCHEMA", {})
        self.assertEqual(caught.exception.kind, "network")


if __name__ == "__main__":
    unittest.main()
