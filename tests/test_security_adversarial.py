import base64
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from pydantic import ValidationError

from agentmanager.adapters.base import AgentRunResult
from agentmanager.adapters.fake import FakeAdapter
from agentmanager.eval import _csv_safe
from agentmanager.models import TaskContract
from agentmanager.provider import redact_secrets
from agentmanager.scheduler import schedule_tasks
from agentmanager.worktree import PatchBundle, check_scope_violation, create_worktree
from helpers import make_task


def git(repo, *arguments):
    return subprocess.run(
        ["git", "-C", str(repo), *arguments], check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


def task(task_id="T01", scope=None):
    payload = make_task(task_id)
    if scope is not None:
        payload["write_scope"] = scope
    return TaskContract.model_validate(payload)


class SecurityAdversarialTests(unittest.TestCase):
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

    def test_write_scope_rejects_normalization_bypasses(self):
        invalid = ["", "src/file.py ", "src/file.py.", "src\\..\\outside.py", "C:\\temp\\x", "\\\\server\\share\\x"]
        for pattern in invalid:
            with self.subTest(pattern=pattern), self.assertRaises(ValidationError):
                task(scope=[pattern])

    @unittest.skipUnless(os.name == "nt", "Windows case normalization")
    def test_windows_glob_matching_is_case_insensitive(self):
        worktree = create_worktree(self.repo, "T01")
        (worktree / "SRC").mkdir()
        (worktree / "SRC" / "App.PY").write_text("ok", encoding="utf-8")
        self.assertEqual(check_scope_violation(worktree, ["src/*.py"]), [])

    @unittest.skipUnless(os.name == "nt", "Windows junction")
    def test_junction_escape_is_scope_violation(self):
        worktree = create_worktree(self.repo, "T01")
        outside = self.root / "outside"
        outside.mkdir()
        linked = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(worktree / "link"), str(outside)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        if linked.returncode != 0:
            self.skipTest("junction unavailable")
        (outside / "escape.txt").write_text("escape", encoding="utf-8")
        self.assertIn("link", check_scope_violation(worktree, ["link/**"]))

    def test_git_apply_rejects_parent_traversal_patch(self):
        patch_path = self.root / "bad.patch"
        patch_path.write_text(
            "diff --git a/../escape.txt b/../escape.txt\nnew file mode 100644\n--- /dev/null\n+++ b/../escape.txt\n@@ -0,0 +1 @@\n+escape\n",
            encoding="utf-8",
        )
        result = subprocess.run(
            ["git", "-C", str(self.repo), "apply", "--check", str(patch_path)],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.repo.parent / "escape.txt").exists())

    def test_redaction_covers_url_and_base64(self):
        secret = "sk-url-secret"
        variants = [secret, quote(secret, safe=""), base64.b64encode(secret.encode()).decode()]
        for variant in variants:
            with self.subTest(variant=variant):
                self.assertNotIn(variant, redact_secrets(variant, [secret]))

    def test_scheduler_redacts_patch_and_prefixes_log_lines(self):
        secret = "sk-patch-secret"

        def script(contract, worktree):
            (worktree / "T01.txt").write_text(secret, encoding="utf-8")
            return AgentRunResult(exit_code=0, stdout="ok\nforged-line", stderr="", duration_ms=1)

        schedule_tasks([task(scope=["T01.txt"])], self.repo, self.run_dir, FakeAdapter(script), concurrency=1, secrets=[secret])
        self.assertNotIn(secret.encode(), (self.run_dir / "patches" / "T01.patch").read_bytes())
        log = (self.run_dir / "logs" / "T01.stdout.log").read_text(encoding="utf-8")
        self.assertTrue(log.startswith("[T01 stdout] "))
        self.assertIn("[T01 stdout] forged-line", log)

    def test_direct_write_to_main_repository_fails_task(self):
        def script(contract, worktree):
            (self.repo / "escaped.txt").write_text("escape", encoding="utf-8")
            return AgentRunResult(exit_code=0, stdout="ok", stderr="", duration_ms=1)

        execution = schedule_tasks([task(scope=["T01.txt"])], self.repo, self.run_dir, FakeAdapter(script), concurrency=1)
        self.assertEqual(execution.tasks[0].status, "failed")
        self.assertEqual(execution.tasks[0].error_kind, "scope_violation")

    def test_patch_size_limit_fails_without_writing_oversized_patch(self):
        bundle = PatchBundle(worktree_path="x", branch="agent/T01", patch=b"x" * 32, files=["T01.txt"], untracked_files=[])

        def script(contract, worktree):
            (worktree / "T01.txt").write_text("ok", encoding="utf-8")
            return AgentRunResult(exit_code=0, stdout="ok", stderr="", duration_ms=1)

        with patch("agentmanager.scheduler.capture_patch", return_value=bundle), patch("agentmanager.scheduler.MAX_PATCH_BYTES", 16):
            execution = schedule_tasks([task(scope=["T01.txt"])], self.repo, self.run_dir, FakeAdapter(script), concurrency=1)
        self.assertEqual(execution.tasks[0].status, "failed")
        self.assertIn("patch", execution.tasks[0].error.lower())
        self.assertFalse((self.run_dir / "patches" / "T01.patch").exists())

    def test_csv_formula_injection_is_escaped(self):
        for value in ("=1+1", "+cmd", "-cmd", "@SUM(A1)", "\tcmd", "\rcmd"):
            with self.subTest(value=value):
                self.assertTrue(_csv_safe(value).startswith("'"))


if __name__ == "__main__":
    unittest.main()
