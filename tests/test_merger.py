import subprocess
import tempfile
import unittest
from pathlib import Path

from agentmanager.adapters.base import AgentRunResult
from agentmanager.adapters.fake import FakeAdapter
from agentmanager.merger import merge_run
from agentmanager.models import TaskContract
from agentmanager.scheduler import schedule_tasks
from helpers import make_task


def git(repo, *arguments):
    return subprocess.run(
        ["git", "-C", str(repo), *arguments], check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


def task(task_id, scope, validation_command="python -c \"raise SystemExit(0)\""):
    payload = make_task(task_id)
    payload["write_scope"] = scope
    payload["validation"] = [{"command": validation_command, "cwd": ".", "expected_exit_code": 0}]
    return TaskContract.model_validate(payload)


class MergerTests(unittest.TestCase):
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
        self.run_dir = self.root / "runs" / "run-1"

    def tearDown(self):
        self.temporary.cleanup()

    def execute(self, tasks, script):
        return schedule_tasks(tasks, self.repo, self.run_dir, FakeAdapter(script), concurrency=2)

    def test_applies_patches_in_topological_order(self):
        def script(contract, worktree):
            (worktree / f"{contract.id}.txt").write_text(contract.id, encoding="utf-8")
            return AgentRunResult(exit_code=0, stdout="ok", stderr="", duration_ms=1)

        tasks = [task("T01", ["T01.txt"]), task("T02", ["T02.txt"])]
        tasks[1].depends_on = ["T01"]
        execution = self.execute(tasks, script)
        report = merge_run(self.repo, self.run_dir, tasks, execution)
        self.assertEqual(report.status, "applied")
        self.assertEqual(report.applied_tasks, ["T01", "T02"])
        self.assertTrue((self.repo / "T01.txt").is_file())
        self.assertTrue((self.repo / "T02.txt").is_file())

    def test_conflict_stops_and_preserves_both_patch_paths(self):
        def script(contract, worktree):
            (worktree / "README.md").write_text(f"{contract.id}\n", encoding="utf-8")
            return AgentRunResult(exit_code=0, stdout="ok", stderr="", duration_ms=1)

        tasks = [task("T01", ["README.md"]), task("T02", ["README.md"])]
        execution = self.execute(tasks, script)
        report = merge_run(self.repo, self.run_dir, tasks, execution)
        self.assertEqual(report.status, "conflict")
        self.assertEqual(report.applied_tasks, ["T01"])
        self.assertEqual(report.conflicts[0].task_id, "T02")
        self.assertIn("README.md", report.conflicts[0].files)
        self.assertIn(str(self.run_dir / "patches" / "T01.patch"), report.conflicts[0].conflicting_patch_paths)
        self.assertEqual((self.repo / "README.md").read_text(encoding="utf-8"), "T01\n")
        self.assertTrue((self.run_dir / "merge_report.json").is_file())

    def test_validation_is_off_by_default_and_failure_stops_when_enabled(self):
        def script(contract, worktree):
            (worktree / "T01.txt").write_text("ok", encoding="utf-8")
            return AgentRunResult(exit_code=0, stdout="ok", stderr="", duration_ms=1)

        tasks = [task("T01", ["T01.txt"], "python -c \"raise SystemExit(3)\"")]
        execution = self.execute(tasks, script)
        report = merge_run(self.repo, self.run_dir, tasks, execution, validation_enabled=False)
        self.assertEqual(report.status, "applied")
        git(self.repo, "reset", "--hard")
        git(self.repo, "clean", "-fd")
        execution = self.execute(tasks, script)
        report = merge_run(self.repo, self.run_dir, tasks, execution, validation_enabled=True)
        self.assertEqual(report.status, "failed")
        self.assertIn("validation", report.error)


if __name__ == "__main__":
    unittest.main()
