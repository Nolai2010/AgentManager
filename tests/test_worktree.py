import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from agentmanager.worktree import capture_patch, check_scope_violation, cleanup_worktree, create_worktree


def git(repo, *arguments):
    return subprocess.run(
        ["git", "-C", str(repo), *arguments],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()


class WorktreeTests(unittest.TestCase):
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

    def tearDown(self):
        self.temporary.cleanup()

    def test_create_worktree_uses_sibling_directory_and_is_idempotent(self):
        first = create_worktree(self.repo, "T01")
        second = create_worktree(self.repo, "T01")
        self.assertEqual(first, second)
        self.assertTrue(os.path.samefile(first.parent, self.repo.parent))
        self.assertEqual(first.name, "repo-wt-T01")
        self.assertIn("agent/T01", git(first, "branch", "--show-current"))

    def test_capture_patch_includes_untracked_and_binary_files(self):
        worktree = create_worktree(self.repo, "T01")
        (worktree / "new.txt").write_text("new\n", encoding="utf-8")
        (worktree / "image.bin").write_bytes(b"\x00\x01\x02")
        bundle = capture_patch(worktree)
        self.assertIn("new.txt", bundle.files)
        self.assertIn("image.bin", bundle.untracked_files)
        self.assertIn(b"GIT binary patch", bundle.patch)

    def test_scope_violation_returns_outside_files(self):
        worktree = create_worktree(self.repo, "T01")
        (worktree / "src").mkdir()
        (worktree / "src" / "ok.py").write_text("ok", encoding="utf-8")
        (worktree / "outside.py").write_text("outside", encoding="utf-8")
        self.assertEqual(check_scope_violation(worktree, ["src/**/*.py"]), ["outside.py"])

    def test_cleanup_removes_success_but_keeps_failure_scene(self):
        worktree = create_worktree(self.repo, "T01")
        self.assertTrue(cleanup_worktree(worktree, self.repo))
        self.assertFalse(worktree.exists())
        failed = create_worktree(self.repo, "T02")
        self.assertFalse(cleanup_worktree(failed, self.repo, keep_on_failure=True, failed=True))
        self.assertTrue(failed.exists())


if __name__ == "__main__":
    unittest.main()
