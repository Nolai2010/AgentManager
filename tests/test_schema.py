import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentmanager.models import planning_json_schema
from agentmanager.schema import check_schema, default_schema_path, schema_text, write_schema


class SchemaTests(unittest.TestCase):
    def test_rendered_schema_matches_pydantic(self):
        self.assertEqual(json.loads(schema_text()), planning_json_schema())

    def test_checked_in_schema_matches_pydantic(self):
        root = Path(__file__).resolve().parents[1]
        self.assertTrue(check_schema(root / "schemas" / "planning-result.schema.json"))

    def test_write_schema_creates_valid_json(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "schema.json"
            write_schema(target)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), planning_json_schema())

    def test_frozen_build_reads_schema_from_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "schemas" / "planning-result.schema.json"
            target.parent.mkdir()
            target.write_text(schema_text(), encoding="utf-8")
            with patch.object(sys, "_MEIPASS", str(root), create=True):
                self.assertEqual(default_schema_path(), target)
                self.assertTrue(check_schema())


if __name__ == "__main__":
    unittest.main()
