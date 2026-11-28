import unittest

from agentmanager.probe import probe_provider
from agentmanager.provider import ProviderClient, ProviderError, ProviderSettings
from fake_provider import FakeProvider


def payload(status="ok"):
    return {
        "choices": [{"message": {"content": '{"status":"ok"}' if status == "ok" else '{"status":"bad"}'}}],
        "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4},
    }


def unsupported():
    return 400, {"error": {"message": "response_format json_schema strict is not supported"}}


class ProbeTests(unittest.TestCase):
    def settings(self, server):
        return ProviderSettings(base_url=server.base_url, api_key="secret", model="test-model")

    def test_valid_strict_probe_selects_strict_mode(self):
        with FakeProvider([(200, payload())]) as server:
            with ProviderClient(self.settings(server)) as client:
                result = probe_provider(client)
            self.assertEqual(result.mode, "STRICT_SCHEMA")
            self.assertTrue(result.strict_supported)
            self.assertEqual(result.probe_calls, 1)
            self.assertEqual(result.usage.input_tokens, 3)

    def test_strict_rejection_falls_back_to_schema_mode(self):
        with FakeProvider([unsupported(), (200, payload())]) as server:
            with ProviderClient(self.settings(server)) as client:
                result = probe_provider(client)
            self.assertEqual(result.mode, "JSON_SCHEMA")
            self.assertTrue(result.json_schema_supported)
            self.assertFalse(result.strict_supported)
            self.assertEqual(result.probe_calls, 2)
            self.assertEqual(result.usage.input_tokens, 6)

    def test_two_format_rejections_select_validator_mode(self):
        with FakeProvider([unsupported(), unsupported()]) as server:
            with ProviderClient(self.settings(server)) as client:
                result = probe_provider(client)
            self.assertEqual(result.mode, "VALIDATOR_RETRY")
            self.assertFalse(result.json_schema_supported)
            self.assertEqual(result.probe_calls, 2)

    def test_invalid_strict_output_retries_with_plain_schema(self):
        with FakeProvider([(200, {"choices": [{"message": {"content": "not json"}}]}), (200, payload())]) as server:
            with ProviderClient(self.settings(server)) as client:
                result = probe_provider(client)
            self.assertEqual(result.mode, "JSON_SCHEMA")
            self.assertEqual(result.probe_calls, 2)

    def test_schema_output_must_match_probe_contract(self):
        with FakeProvider([(200, payload("bad")), (200, payload("bad"))]) as server:
            with ProviderClient(self.settings(server)) as client:
                result = probe_provider(client)
            self.assertEqual(result.mode, "VALIDATOR_RETRY")

    def test_auth_failure_is_not_degraded(self):
        with FakeProvider([(401, {"error": {"message": "unauthorized"}})]) as server:
            with ProviderClient(self.settings(server)) as client:
                with self.assertRaises(ProviderError) as caught:
                    probe_provider(client)
            self.assertEqual(caught.exception.kind, "authentication")
            self.assertEqual(len(server.requests), 1)

    def test_rate_limit_is_not_degraded(self):
        with FakeProvider([(429, {"error": {"message": "slow down"}})]) as server:
            with ProviderClient(self.settings(server)) as client:
                with self.assertRaises(ProviderError) as caught:
                    probe_provider(client)
            self.assertEqual(caught.exception.kind, "rate_limit")
            self.assertEqual(len(server.requests), 1)


if __name__ == "__main__":
    unittest.main()
