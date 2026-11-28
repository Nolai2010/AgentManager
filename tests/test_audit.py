import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from agentmanager.audit import capture_audit, preflight_repository
from agentmanager.drift import evaluate_drift
from agentmanager.models import TaskContract
from agentmanager.worktree import create_worktree
from helpers import make_task


def git(repo, *arguments):
    return subprocess.run(
        ["git", "-C", str(repo), *arguments], check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


class AuditTests(unittest.TestCase):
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
        payload = make_task("T01")
        payload["write_scope"] = ["src/**/*.py"]
        self.task = TaskContract.model_validate(payload)
        self.run_dir = self.root / "runs" / "run-1"

    def tearDown(self):
        self.temporary.cleanup()

    def test_audit_record_is_immutable_and_contains_required_evidence(self):
        base_head, pre_clean = preflight_repository(self.repo)
        worktree = create_worktree(self.repo, "T01")
        (worktree / "src").mkdir()
        (worktree / "src" / "ok.py").write_text("ok", encoding="utf-8")
        (worktree / "outside.txt").write_text("outside", encoding="utf-8")
        audit = capture_audit(self.run_dir, self.task, self.repo, worktree, base_head, pre_clean)
        path = Path(audit.path)
        first = path.read_bytes()
        self.assertTrue(audit.pre_clean)
        self.assertEqual(audit.changed_files, ["outside.txt", "src/ok.py"])
        self.assertEqual(audit.glob_matches, {"outside.txt": False, "src/ok.py": True})
        self.assertEqual(len(audit.contract_hash), 64)
        with self.assertRaises(FileExistsError):
            capture_audit(self.run_dir, self.task, self.repo, worktree, base_head, pre_clean, path=path)
        self.assertEqual(path.read_bytes(), first)

    def test_dirty_repository_fails_preflight(self):
        (self.repo / "dirty.txt").write_text("dirty", encoding="utf-8")
        base_head, pre_clean = preflight_repository(self.repo)
        self.assertTrue(base_head)
        self.assertFalse(pre_clean)

    def test_structural_drift_is_heuristic_and_requires_review(self):
        base_head, pre_clean = preflight_repository(self.repo)
        worktree = create_worktree(self.repo, "T01")
        (worktree / "src").mkdir()
        (worktree / "docs").mkdir()
        (worktree / "src" / "ok.py").write_text("ok", encoding="utf-8")
        (worktree / "docs" / "note.md").write_text("note", encoding="utf-8")
        audit = capture_audit(self.run_dir, self.task, self.repo, worktree, base_head, pre_clean)
        drift = evaluate_drift(audit)
        self.assertTrue(drift["scope_drift"])
        self.assertTrue(drift["structural_drift"])
        self.assertEqual(drift["confidence"], "heuristic")
        self.assertTrue(drift["intent_review_required"])


if __name__ == "__main__":
    unittest.main()
