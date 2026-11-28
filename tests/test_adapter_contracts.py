import unittest
from pathlib import Path
from unittest.mock import patch

from agentmanager.adapters.claude_code import ClaudeCodeAdapter
from agentmanager.adapters.codex import CodexAdapter
from agentmanager.adapters.qoder import QoderAdapter
from agentmanager.models import TaskContract
from helpers import make_task


FIXTURES = Path(__file__).resolve().parent / "fixtures" / "adapters"


class AdapterContractTests(unittest.TestCase):
    def task(self):
        return TaskContract.model_validate(make_task("T01"))

    def claude(self, name):
        payload = (FIXTURES / name).read_text(encoding="utf-8")
        with patch("agentmanager.adapters.claude_code.run_process", return_value=(0, payload, "", False)):
            return ClaudeCodeAdapter().run(self.task(), Path.cwd(), 5)

    def codex(self, name):
        payload = (FIXTURES / name).read_text(encoding="utf-8")
        with patch("agentmanager.adapters.codex.run_process", return_value=(0, payload, "", False)):
            return CodexAdapter().run(self.task(), Path.cwd(), 5)

    def test_claude_success_fixture(self):
        result = self.claude("claude_success.json")
        self.assertIsNone(result.error_kind)
        self.assertEqual(result.structured_output["result"], "done")

    def test_claude_exit_zero_error_fixture(self):
        result = self.claude("claude_error.json")
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.error_kind, "unknown")

    def test_claude_unknown_subtype_is_rejected(self):
        result = self.claude("claude_unknown_subtype.json")
        self.assertEqual(result.error_kind, "unknown")

    def test_claude_missing_result_is_rejected(self):
        result = self.claude("claude_missing_result.json")
        self.assertEqual(result.error_kind, "unknown")

    def test_codex_success_fixture(self):
        result = self.codex("codex_success.jsonl")
        self.assertIsNone(result.error_kind)
        self.assertEqual(result.structured_output, "final")

    def test_codex_error_event_is_rejected(self):
        result = self.codex("codex_error.jsonl")
        self.assertEqual(result.error_kind, "rate_limit")

    def test_codex_truncated_jsonl_is_rejected(self):
        result = self.codex("codex_truncated.jsonl")
        self.assertEqual(result.error_kind, "unknown")

    def test_codex_missing_final_is_rejected(self):
        result = self.codex("codex_missing_final.jsonl")
        self.assertEqual(result.error_kind, "unknown")

    def test_qoder_remains_placeholder(self):
        with self.assertRaises(NotImplementedError):
            QoderAdapter().run(self.task(), Path.cwd(), 5)


if __name__ == "__main__":
    unittest.main()
