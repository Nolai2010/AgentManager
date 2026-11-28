import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from agentmanager.adapters.base import AgentRunResult
from agentmanager.adapters.fake import FakeAdapter
from agentmanager.models import TaskContract
from agentmanager.scheduler import schedule_tasks
from helpers import make_task


def git(repo, *arguments):
    return subprocess.run(
        ["git", "-C", str(repo), *arguments], check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


def task(task_id, scope, depends_on=None):
    payload = make_task(task_id, depends_on)
    payload["write_scope"] = scope
    return TaskContract.model_validate(payload)


class SchedulerTests(unittest.TestCase):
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

    def test_three_independent_tasks_run_in_parallel(self):
        barrier = threading.Barrier(3)

        def script(contract, worktree):
            barrier.wait(timeout=10)
            (worktree / f"{contract.id}.txt").write_text(contract.id, encoding="utf-8")
            return AgentRunResult(exit_code=0, stdout="ok", stderr="", duration_ms=1)

        tasks = [task("T01", ["T01.txt"]), task("T02", ["T02.txt"]), task("T03", ["T03.txt"])]
        execution = schedule_tasks(tasks, self.repo, self.run_dir, FakeAdapter(script), concurrency=3)
        self.assertEqual([item.status for item in execution.tasks], ["done", "done", "done"])
        self.assertTrue((self.run_dir / "patches" / "T01.patch").is_file())
        self.assertTrue((self.run_dir / "logs" / "T01.stdout.log").is_file())
        self.assertTrue((self.run_dir / "execution.json").is_file())

    def test_overlapping_scope_is_serialized_with_reason(self):
        lock = threading.Lock()
        active = 0
        maximum = 0

        def script(contract, worktree):
            nonlocal active, maximum
            with lock:
                active += 1
                maximum = max(maximum, active)
            (worktree / "shared.txt").write_text(contract.id, encoding="utf-8")
            with lock:
                active -= 1
            return AgentRunResult(exit_code=0, stdout="ok", stderr="", duration_ms=1)

        tasks = [task("T01", ["shared.txt"]), task("T02", ["shared.txt"])]
        execution = schedule_tasks(tasks, self.repo, self.run_dir, FakeAdapter(script), concurrency=2)
        self.assertEqual(maximum, 1)
        self.assertTrue(all(item.status == "done" for item in execution.tasks))
        self.assertIn("shared write_scope", execution.tasks[1].queue_reason)

    def test_scope_violation_fails_only_the_offending_task(self):
        def script(contract, worktree):
            name = "outside.txt" if contract.id == "T01" else "T02.txt"
            (worktree / name).write_text(contract.id, encoding="utf-8")
            return AgentRunResult(exit_code=0, stdout="ok", stderr="", duration_ms=1)

        tasks = [task("T01", ["T01.txt"]), task("T02", ["T02.txt"])]
        execution = schedule_tasks(tasks, self.repo, self.run_dir, FakeAdapter(script), concurrency=2)
        self.assertEqual(execution.tasks[0].status, "failed")
        self.assertEqual(execution.tasks[0].error_kind, "scope_violation")
        self.assertEqual(execution.tasks[1].status, "done")
        self.assertTrue(Path(execution.tasks[0].worktree_path).exists())

    def test_dirty_main_repository_fails_before_adapter_starts(self):
        (self.repo / "dirty.txt").write_text("dirty", encoding="utf-8")
        called = []

        def script(contract, worktree):
            called.append(contract.id)
            raise AssertionError("adapter must not start")

        execution = schedule_tasks([task("T01", ["T01.txt"])], self.repo, self.run_dir, FakeAdapter(script), concurrency=1)
        self.assertEqual(called, [])
        self.assertEqual(execution.tasks[0].status, "failed")
        self.assertIn("pre_clean", execution.tasks[0].error)
        self.assertTrue(list((self.run_dir / "audit").glob("T01-*.json")))

    def test_adapter_error_payload_fails_even_with_exit_zero(self):
        def script(contract, worktree):
            return AgentRunResult(
                exit_code=0,
                stdout="",
                stderr="",
                structured_output={"is_error": True},
                duration_ms=1,
                error_kind="unknown",
            )

        execution = schedule_tasks([task("T01", ["T01.txt"])], self.repo, self.run_dir, FakeAdapter(script), concurrency=1)
        self.assertEqual(execution.tasks[0].status, "failed")
        self.assertEqual(execution.tasks[0].error_kind, "unknown")

    def test_cleanup_failure_keeps_worktree_and_marks_failed(self):
        tasks = [task("T01", ["T01.txt"])]
        with patch("agentmanager.scheduler.cleanup_worktree", return_value=False):
            execution = schedule_tasks(tasks, self.repo, self.run_dir, FakeAdapter(), concurrency=1)
        self.assertEqual(execution.tasks[0].status, "failed")
        self.assertIn("cleanup", execution.tasks[0].error)
        self.assertTrue(Path(execution.tasks[0].worktree_path).exists())

    def test_concurrency_hard_limit_is_eight(self):
        with self.assertRaises(ValueError):
            schedule_tasks([], self.repo, self.run_dir, FakeAdapter(), concurrency=9)


if __name__ == "__main__":
    unittest.main()
