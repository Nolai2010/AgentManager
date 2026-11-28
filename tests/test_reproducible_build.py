import hashlib
import tempfile
import unittest
from pathlib import Path

import yaml

from scripts.reproducible_build import validate_lock, write_manifest


class ReproducibleBuildTests(unittest.TestCase):
    def test_lock_requires_exact_pins(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "requirements.lock"
            path.write_text("alpha==1.2.3\nbeta==4.5.6\n", encoding="utf-8")
            self.assertEqual(validate_lock(path), ["alpha", "beta"])
            path.write_text("alpha>=1.2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_lock(path)

    def test_windows_ci_and_templates_are_valid(self):
        root = Path(__file__).resolve().parents[1]
        workflow = yaml.load((root / ".github" / "workflows" / "windows.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        job = workflow["jobs"]["test-and-build"]
        self.assertEqual(job["runs-on"], "windows-latest")
        self.assertEqual(job["env"]["PYTHONIOENCODING"], "utf-8")
        uses = [step.get("uses") for step in job["steps"] if step.get("uses")]
        self.assertEqual(uses, ["actions/checkout@v4.2.2", "actions/setup-python@v5.6.0"])
        for name in ("bug_report.yml", "feature_request.yml"):
            payload = yaml.load((root / ".github" / "ISSUE_TEMPLATE" / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
            self.assertIn("body", payload)
        self.assertTrue((root / ".github" / "pull_request_template.md").is_file())

    def test_manifest_contains_relative_paths_and_sha256(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "AgentManager.exe").write_bytes(b"exe")
            (root / "_internal").mkdir()
            (root / "_internal" / "data.bin").write_bytes(b"data")
            output = write_manifest(root, root / "SHA256SUMS.txt")
            lines = output.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertTrue(any(line.endswith("AgentManager.exe") and hashlib.sha256(b"exe").hexdigest() in line for line in lines))
            self.assertTrue(any(line.endswith("_internal/data.bin") for line in lines))


if __name__ == "__main__":
    unittest.main()
