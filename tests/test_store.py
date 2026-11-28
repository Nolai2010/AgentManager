import json
import tempfile
import unittest
from pathlib import Path

from agentmanager.models import ExecutionRecord, MergeReport, TaskExecution
from agentmanager.store import RunStore, atomic_write_json, atomic_write_text
from agentmanager.validator import validate_planning_payload
from helpers import ready_payload


class StoreTests(unittest.TestCase):
    def test_atomic_text_write_replaces_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "value.txt"
            atomic_write_text(target, "first")
            atomic_write_text(target, "second")
            self.assertEqual(target.read_text(encoding="utf-8"), "second")
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_atomic_json_write_is_utf8(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "value.json"
            atomic_write_json(target, {"名称": "智能体协调器"})
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"名称": "智能体协调器"})

    def test_run_round_trip_and_expected_files(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            record = store.create("修复空输入", "https://example.com/v1", "model-a")
            report, result = validate_planning_payload(ready_payload())
            record.result = result
            record.validation = report
            record.raw_responses = ['{"redacted": true}']
            record.mode = "STRICT_SCHEMA"
            store.save(record)
            loaded = store.load_run(record.run_id)
            self.assertEqual(loaded.request, "修复空输入")
            self.assertEqual(loaded.result.spec.title, "修复计算器空输入")
            run_dir = Path(directory) / record.run_id
            for name in ("request.md", "result.json", "spec.json", "spec.md", "tasks.md", "validation.json", "raw.json", "run.json"):
                self.assertTrue((run_dir / name).is_file(), name)
            self.assertEqual(json.loads((run_dir / "spec.json").read_text(encoding="utf-8")), ready_payload())
            self.assertIn("depends_on", (run_dir / "tasks.md").read_text(encoding="utf-8"))

    def test_run_record_has_no_api_key_field(self):
        with tempfile.TemporaryDirectory() as directory:
            record = RunStore(Path(directory)).create("需求", "https://example.com/v1", "model-a")
            self.assertNotIn("api_key", record.model_dump())

    def test_save_redacts_known_secret_from_every_text_file(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            record = store.create("需求", "https://example.com/v1", "model-a")
            report, result = validate_planning_payload(ready_payload())
            result.spec.title = "sk-test-secret"
            record.result = result
            record.validation = report
            record.raw_responses = ["sk-test-secret"]
            store.save(record, secrets=["sk-test-secret"])
            for path in (Path(directory) / record.run_id).iterdir():
                self.assertNotIn("sk-test-secret", path.read_text(encoding="utf-8"), path.name)

    def test_save_redacts_split_secret_from_raw_and_error(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            record = store.create("需求", "https://example.com/v1", "model-a")
            secret = "sk-split-secret"
            record.raw_responses = [f"{secret[:5]} {secret[5:]}"]
            record.error = f"Traceback:\n  raise ValueError('{secret}')"
            store.save(record, secrets=[secret])
            for name in ("run.json", "raw.json"):
                text = (Path(directory) / record.run_id / name).read_text(encoding="utf-8")
                self.assertNotIn(secret[:5], text)
                self.assertNotIn(secret[5:], text)

    def test_list_runs_returns_saved_run(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            record = store.create("需求", "https://example.com/v1", "model-a")
            self.assertEqual([item.run_id for item in store.list_runs()], [record.run_id])

    def test_phase_two_artifacts_round_trip_and_redact_logs(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            record = store.create("需求", "https://example.com/v1", "model-a")
            execution = ExecutionRecord(
                run_id=record.run_id,
                adapter="FakeAdapter",
                concurrency=2,
                tasks=[TaskExecution(task_id="T01", status="done")],
                created_at="now",
                updated_at="now",
            )
            store.save_execution(record.run_id, execution)
            store.save_merge_report(record.run_id, MergeReport(run_id=record.run_id, status="applied"))
            store.save_patch(record.run_id, "T01", b"patch")
            store.save_log(record.run_id, "T01", "stdout", "sk-test-secret", secrets=["sk-test-secret"])
            self.assertEqual(store.load_execution(record.run_id), execution)
            self.assertEqual(store.load_merge_report(record.run_id).status, "applied")
            self.assertEqual(store.read_patch(record.run_id, "T01"), b"patch")
            self.assertNotIn("sk-test-secret", store.read_log(record.run_id, "T01", "stdout"))

    def test_invalid_run_id_cannot_escape_root(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            with self.assertRaises(ValueError):
                store.load_run("../outside")


if __name__ == "__main__":
    unittest.main()
