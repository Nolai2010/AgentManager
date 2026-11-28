import json
import tempfile
import unittest
from pathlib import Path

from agentmanager.audit import contract_hash
from agentmanager.export import export_tasks
from agentmanager.models import TaskContract
from helpers import make_task


class ExportTests(unittest.TestCase):
    def test_markdown_and_json_exports_carry_contract_hash(self):
        task = TaskContract.model_validate(make_task("T01"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = export_tasks(task, root)
            self.assertTrue(paths["markdown"].is_file())
            self.assertTrue(paths["json"].is_file())
            self.assertIn(contract_hash(task), paths["markdown"].read_text(encoding="utf-8"))
            payload = json.loads(paths["json"].read_text(encoding="utf-8"))
            self.assertEqual(payload["contract_hash"], contract_hash(task))
            self.assertEqual(payload["task"]["id"], "T01")


if __name__ == "__main__":
    unittest.main()
