import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentmanager.merger import execute_validations
from agentmanager.metrics import write_metrics
from agentmanager.models import ExecutionRecord, TaskContract, TaskExecution
from helpers import make_task


class MetricsTests(unittest.TestCase):
    def test_metrics_include_all_attribution_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            run_dir = Path(directory) / "run-1"
            execution = ExecutionRecord(
                run_id="run-1",
                adapter="FakeAdapter",
                concurrency=3,
                status="completed",
                tasks=[TaskExecution(task_id="T01", status="done", scope_drift=True, scope_violation_files=["outside.txt"], structural_drift=True, intent_review_required=True)],
                created_at="now",
                updated_at="now",
            )
            write_metrics(
                run_dir,
                execution,
                model_id="model-a",
                model_version="v1",
                provider_mode="STRICT_SCHEMA",
                agent="fake",
                skill_hash="a" * 64,
                task_type="bug",
                env={"os": "Windows", "python": "3.14", "git": "2.x"},
            )
            metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
            for field in ("model_id", "model_version", "provider_mode", "agent_type", "skill_config_hash", "task_type", "concurrency", "env"):
                self.assertIn(field, metrics)
            task = metrics["tasks"][0]
            self.assertEqual(task["human_edit_minutes"], "unknown")
            self.assertTrue(task["scope_drift"])
            self.assertEqual(task["scope_violation_files"], ["outside.txt"])
            self.assertTrue(task["intent_review_required"])
            self.assertFalse(task["execution_pass"])

    def test_validation_four_states(self):
        task = TaskContract.model_validate(make_task("T01"))
        with patch("agentmanager.merger.subprocess.run") as run:
            run.return_value.returncode = 0
            self.assertEqual(execute_validations(task, Path.cwd()), "PASSED")
            run.return_value.returncode = 1
            self.assertEqual(execute_validations(task, Path.cwd()), "FAILED")
            run.side_effect = subprocess.TimeoutExpired("cmd", 1)
            self.assertEqual(execute_validations(task, Path.cwd()), "ERROR")


if __name__ == "__main__":
    unittest.main()
