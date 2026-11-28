import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentmanager.adapters import get_adapter
from agentmanager.adapters.base import AgentAdapterConfig, isolated_cli_environment
from agentmanager.adapters.claude_code import ClaudeCodeAdapter
from agentmanager.adapters.codex import CodexAdapter
from agentmanager.adapters.fake import FakeAdapter
from agentmanager.models import TaskContract
from helpers import make_task


class AdapterTests(unittest.TestCase):
    def task(self, task_id="T01"):
        return TaskContract.model_validate(make_task(task_id))

    def test_fake_adapter_can_write_inside_worktree(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def script(task, worktree):
                (worktree / "result.txt").write_text(task.id, encoding="utf-8")
                from agentmanager.adapters.base import AgentRunResult

                return AgentRunResult(exit_code=0, stdout="ok", stderr="", structured_output={"task": task.id}, duration_ms=1)

            result = FakeAdapter(script=script).run(self.task(), root, 5)
            self.assertIsNone(result.error_kind)
            self.assertEqual((root / "result.txt").read_text(encoding="utf-8"), "T01")

    def test_claude_error_payload_fails_even_with_exit_zero(self):
        payload = {"subtype": "error_during_execution", "is_error": True, "result": "denied"}
        with patch("agentmanager.adapters.claude_code.run_process", return_value=(0, json.dumps(payload), "", False)):
            result = ClaudeCodeAdapter().run(self.task(), Path.cwd(), 5)
        self.assertEqual(result.error_kind, "unknown")
        self.assertEqual(result.structured_output, payload)

    def test_claude_derives_allowed_tools_from_write_scope(self):
        payload = {"subtype": "success", "is_error": False, "result": "done"}
        with patch("agentmanager.adapters.claude_code.run_process", return_value=(0, json.dumps(payload), "", False)) as run:
            ClaudeCodeAdapter().run(self.task(), Path.cwd(), 5)
        command = run.call_args.args[0]
        self.assertIn("--output-format", command)
        self.assertIn("--permission-mode", command)
        self.assertIn("dontAsk", command)
        self.assertIn("--bare", command)
        self.assertIn("Read,Edit(src/calculator.py),Write(src/calculator.py),Edit(tests/test_calculator.py),Write(tests/test_calculator.py)", command)

    def test_codex_extracts_final_agent_message_from_jsonl(self):
        events = "\n".join(
            [
                json.dumps({"type": "thread.started", "thread_id": "x"}),
                json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "final result"}}),
                json.dumps({"type": "turn.completed"}),
            ]
        )
        with patch("agentmanager.adapters.codex.run_process", return_value=(0, events, "", False)):
            result = CodexAdapter().run(self.task(), Path.cwd(), 5)
        self.assertIsNone(result.error_kind)
        self.assertEqual(result.structured_output, "final result")

    def test_codex_error_event_fails_even_with_exit_zero(self):
        events = json.dumps({"type": "error", "message": "rate limited"})
        with patch("agentmanager.adapters.codex.run_process", return_value=(0, events, "", False)):
            result = CodexAdapter().run(self.task(), Path.cwd(), 5)
        self.assertEqual(result.error_kind, "rate_limit")

    def test_qoder_is_an_explicit_placeholder(self):
        with self.assertRaises(NotImplementedError):
            get_adapter("qoder").run(self.task(), Path.cwd(), 5)

    def test_isolated_environment_drops_global_config_and_proxies(self):
        config = AgentAdapterConfig(env={"OPENAI_API_KEY": "explicit"})
        with isolated_cli_environment(config) as environment:
            self.assertNotIn("HTTP_PROXY", environment)
            self.assertNotIn("ANTHROPIC_API_KEY", environment)
            self.assertEqual(environment["OPENAI_API_KEY"], "explicit")
            self.assertEqual(environment["CODEX_HOME"], environment["CLAUDE_CONFIG_DIR"])
            self.assertTrue(Path(environment["HOME"]).is_dir())


if __name__ == "__main__":
    unittest.main()
