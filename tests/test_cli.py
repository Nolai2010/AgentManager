import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentmanager.cli import main
from fake_provider import FakeProvider
from helpers import ready_payload


def probe_response():
    return {
        "choices": [{"message": {"content": '{"status":"ok"}'}}],
        "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
    }


def model_response(payload):
    return {
        "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
    }


class CliTests(unittest.TestCase):
    def run_cli(self, arguments, environment=None):
        output = io.StringIO()
        with patch.dict(os.environ, environment or {}, clear=False):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                code = main(arguments)
        return code, output.getvalue()

    def test_help_returns_zero_without_network(self):
        code, output = self.run_cli(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("AgentManager", output)

    def test_no_arguments_launches_desktop_ui(self):
        with patch("agentmanager.cli.launch_ui", return_value=0) as launch:
            code, _ = self.run_cli([])
        self.assertEqual(code, 0)
        launch.assert_called_once_with()

    def test_schema_check_returns_zero(self):
        code, output = self.run_cli(["schema", "check"])
        self.assertEqual(code, 0)
        self.assertIn("一致", output)

    def test_direct_entry_script_supports_frozen_execution(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, str(root / "src" / "agentmanager" / "__main__.py"), "schema", "check"],
                cwd=directory,
                env={**os.environ, "PYTHONPATH": str(root / "src"), "PYTHONIOENCODING": "utf-8"},
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("schema 与 Pydantic 模型一致", result.stdout)

    def test_plan_reads_request_file_and_key_from_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            request = root / "request.txt"
            request.write_text("修复空输入导致计算崩溃的问题", encoding="utf-8")
            with FakeProvider([(200, probe_response()), (200, model_response(ready_payload()))]) as server:
                code, output = self.run_cli(
                    [
                        "plan",
                        "--request-file",
                        str(request),
                        "--base-url",
                        server.base_url,
                        "--model",
                        "test-model",
                        "--runs-dir",
                        str(root / "runs"),
                    ],
                    {"AGENTMANAGER_API_KEY": "sk-cli-secret"},
                )
            self.assertEqual(code, 0, output)
            self.assertIn("run_id=", output)
            runs = list((root / "runs").glob("*/run.json"))
            self.assertEqual(len(runs), 1)
            self.assertNotIn("sk-cli-secret", output)
            record = json.loads(runs[0].read_text(encoding="utf-8"))
            self.assertEqual(record["mode"], "STRICT_SCHEMA")

    def test_plan_rejects_blank_request_before_network(self):
        code, _ = self.run_cli(["plan", "--request", "   "])
        self.assertEqual(code, 2)

    def test_plan_without_key_returns_configuration_error(self):
        with FakeProvider([]) as server:
            code, output = self.run_cli(
                [
                    "plan",
                    "--request",
                    "修复空输入",
                    "--base-url",
                    server.base_url,
                    "--model",
                    "test-model",
                ],
                {"AGENTMANAGER_API_KEY": ""},
            )
            self.assertEqual(server.requests, [])
        self.assertEqual(code, 2)
        self.assertIn("API Key", output)

    def test_provider_failure_returns_one_and_keeps_run(self):
        with tempfile.TemporaryDirectory() as directory:
            with FakeProvider([(401, {"error": {"message": "unauthorized"}})]) as server:
                code, output = self.run_cli(
                    [
                        "plan",
                        "--request",
                        "修复空输入",
                        "--base-url",
                        server.base_url,
                        "--model",
                        "test-model",
                        "--runs-dir",
                        directory,
                    ],
                    {"AGENTMANAGER_API_KEY": "sk-cli-secret"},
                )
            self.assertEqual(code, 1)
            self.assertIn("authentication", output)
            self.assertEqual(len(list(Path(directory).glob("*/run.json"))), 1)

    def test_eval_run_writes_csv_and_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            suite = root / "suite.json"
            suite.write_text(
                json.dumps(
                    {
                        "schema_version": "1.0",
                        "name": "CLI 测试集",
                        "review_guide": [],
                        "cases": [
                            {
                                "id": "E01",
                                "category": "bugfix",
                                "request": "修复空输入",
                                "expected_status": "ready",
                                "required_terms": [],
                                "review_notes": "",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            with FakeProvider([(200, probe_response()), (200, model_response(ready_payload()))]) as server:
                code, output = self.run_cli(
                    [
                        "eval",
                        "run",
                        "--suite",
                        str(suite),
                        "--out",
                        str(root / "results"),
                        "--base-url",
                        server.base_url,
                        "--model",
                        "test-model",
                        "--settings-file",
                        str(root / "settings.json"),
                    ],
                    {"AGENTMANAGER_API_KEY": "sk-cli-secret"},
                )
            self.assertEqual(code, 0, output)
            self.assertIn("first_pass_rate", output)
            self.assertTrue((root / "results" / "results.csv").is_file())
            self.assertTrue((root / "results" / "summary.json").is_file())

    def test_runs_list_shows_persisted_run(self):
        with tempfile.TemporaryDirectory() as directory:
            with FakeProvider([(200, probe_response()), (200, model_response(ready_payload()))]) as server:
                code, _ = self.run_cli(
                    [
                        "plan",
                        "--request",
                        "修复空输入",
                        "--base-url",
                        server.base_url,
                        "--model",
                        "test-model",
                        "--runs-dir",
                        directory,
                    ],
                    {"AGENTMANAGER_API_KEY": "sk-cli-secret"},
                )
            self.assertEqual(code, 0)
            code, output = self.run_cli(["runs", "list", "--runs-dir", directory])
            self.assertEqual(code, 0)
            self.assertIn("ready", output)


if __name__ == "__main__":
    unittest.main()
