import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentmanager.skills import SkillCatalog, SkillError


def write_skill(root, name, frontmatter, body):
    directory = root / name
    directory.mkdir()
    (directory / "SKILL.md").write_text(f"---\n{frontmatter}\n---\n{body}", encoding="utf-8")


class SkillTests(unittest.TestCase):
    def catalog(self, directory, frontmatter, body="# 正文\n"):
        write_skill(directory, "demo-skill", frontmatter, body)
        return SkillCatalog(directory)

    def test_metadata_does_not_parse_body(self):
        with tempfile.TemporaryDirectory() as directory:
            catalog = self.catalog(
                Path(directory),
                "name: demo-skill\ndescription: 第一句话。第二句话。",
                ": [不是 YAML 的正文\n",
            )
            metadata = catalog.metadata("demo-skill")
            self.assertEqual(metadata.name, "demo-skill")
            self.assertEqual(metadata.description, "第一句话。第二句话。")

    def test_body_loads_only_on_request(self):
        with tempfile.TemporaryDirectory() as directory:
            catalog = self.catalog(Path(directory), "name: demo-skill\ndescription: 第一句。第二句。", "# 正文\n规则\n")
            self.assertEqual(catalog.load_body("demo-skill"), "# 正文\n规则\n")

    def test_extra_frontmatter_field_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            catalog = self.catalog(Path(directory), "name: demo-skill\ndescription: 第一句。第二句。\nversion: 1")
            with self.assertRaises(SkillError):
                catalog.list_metadata()

    def test_name_must_match_directory_and_lowercase_hyphens(self):
        with tempfile.TemporaryDirectory() as directory:
            catalog = self.catalog(Path(directory), "name: Demo_Skill\ndescription: 第一句。第二句。")
            with self.assertRaises(SkillError):
                catalog.metadata("demo-skill")

    def test_description_requires_two_sentences(self):
        with tempfile.TemporaryDirectory() as directory:
            catalog = self.catalog(Path(directory), "name: demo-skill\ndescription: 只有一句话。")
            with self.assertRaises(SkillError):
                catalog.metadata("demo-skill")

    def test_repository_contains_three_versioned_skills(self):
        root = Path(__file__).resolve().parents[1]
        names = {item.name for item in SkillCatalog(root / "skills").list_metadata()}
        self.assertEqual(names, {"requirement-to-contract", "contract-validator", "bounded-repair"})

    def test_frozen_build_loads_skills_from_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "skills").mkdir()
            write_skill(root / "skills", "demo-skill", "name: demo-skill\ndescription: 第一句。第二句。", "# 包内正文\n")
            with patch.object(sys, "_MEIPASS", str(root), create=True):
                catalog = SkillCatalog()
            self.assertEqual(catalog.root, root / "skills")
            self.assertEqual(catalog.load_body("demo-skill"), "# 包内正文\n")


if __name__ == "__main__":
    unittest.main()
