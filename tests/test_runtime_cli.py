import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from agentmanager.cli import main
from agentmanager.store import RunStore
from agentmanager.validator import validate_planning_payload
from agentmanager.worktree import create_worktree
from helpers import ready_payload


def git(repo, *arguments):
    return subprocess.run(
        ["git", "-C", str(repo), *arguments], check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


class RuntimeCliTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.email", "test@example.com")
        git(self.repo, "config", "user.name", "Test")
        (self.repo / "README.md").write_text("base\n", encoding="utf-8")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-m", "base")
        self.store = RunStore(self.root / "runs")
        self.record = self.store.create("需求", "https://example.com/v1", "model")
        report, result = validate_planning_payload(ready_payload())
        self.record.result = result
        self.record.validation = report
        self.store.save(self.record)

    def tearDown(self):
        self.temporary.cleanup()

    def run_cli(self, arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main(arguments)
        return code, output.getvalue()

    def test_run_executes_fake_adapter_and_writes_execution(self):
        code, output = self.run_cli(
            [
                "run", "--spec", str(self.store.root / self.record.run_id / "spec.json"),
                "--repo", str(self.repo), "--runs-dir", str(self.store.root),
                "--adapter", "fake", "--concurrency", "2",
            ]
        )
        self.assertEqual(code, 0, output)
        execution = json.loads((self.store.root / self.record.run_id / "execution.json").read_text(encoding="utf-8"))
        self.assertEqual(execution["status"], "completed")
        self.assertEqual([task["status"] for task in execution["tasks"]], ["done", "done", "done"])

    def test_worktree_list_and_clean(self):
        worktree = create_worktree(self.repo, "T01")
        code, output = self.run_cli(["worktree", "list", "--repo", str(self.repo)])
        self.assertEqual(code, 0, output)
        self.assertIn(str(worktree), output)
        code, output = self.run_cli(["worktree", "clean", "--all", "--repo", str(self.repo)])
        self.assertEqual(code, 0, output)
        self.assertFalse(worktree.exists())

    def test_export_writes_markdown_and_json_with_hash(self):
        output = self.root / "export"
        code, text = self.run_cli(
            ["export", "--run", self.record.run_id, "--task", "T01", "--out", str(output), "--runs-dir", str(self.store.root)]
        )
        self.assertEqual(code, 0, text)
        self.assertTrue((output / "T01.md").is_file())
        self.assertIn("contract_hash", (output / "T01.json").read_text(encoding="utf-8"))

    def test_eval_compare_prints_side_by_side_metrics(self):
        second = self.store.create("需求", "https://example.com/v1", "model-b")
        for record in (self.record, second):
            (self.store.root / record.run_id / "metrics.json").write_text(
                json.dumps({"model_id": record.model, "tasks": []}), encoding="utf-8"
            )
        code, output = self.run_cli(
            ["eval", "compare", "--run", self.record.run_id, "--run", second.run_id, "--runs-dir", str(self.store.root)]
        )
        self.assertEqual(code, 0, output)
        self.assertIn("same_requirement", output)

    def test_eval_compare_many_runs_includes_aggregate(self):
        records = [self.record]
        for model in ("model-b", "model-c"):
            records.append(self.store.create("需求", "https://example.com/v1", model))
        for record in records:
            (self.store.root / record.run_id / "metrics.json").write_text(
                json.dumps({"model_id": record.model, "agent_type": "fake", "tasks": []}), encoding="utf-8"
            )
        arguments = ["eval", "compare"]
        for record in records:
            arguments.extend(["--run", record.run_id])
        arguments.extend(["--runs-dir", str(self.store.root)])
        code, output = self.run_cli(arguments)
        self.assertEqual(code, 0, output)
        self.assertIn("aggregate", output)
        self.assertIn("小样本", output)

    def test_patch_show_prints_saved_patch(self):
        self.store.save_patch(self.record.run_id, "T01", b"diff --git a/a b/a\n")
        code, output = self.run_cli(
            ["patch", "show", "--run", self.record.run_id, "--task", "T01", "--runs-dir", str(self.store.root)]
        )
        self.assertEqual(code, 0, output)
        self.assertIn("diff --git", output)


if __name__ == "__main__":
    unittest.main()
