import re
import unittest
from pathlib import Path

from agentmanager.skills import SkillCatalog


ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = [
    "AGENTS.md",
    "README.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "docs/index.md",
    "docs/development/acceptance-standard.md",
    "docs/development/execution-model.md",
    "docs/development/adapter-contracts.md",
    "docs/competitors.md",
]
SKILLS = ["requirement-to-contract", "contract-validator", "bounded-repair"]


class BilingualDocumentationTests(unittest.TestCase):
    def test_every_repository_document_has_both_languages(self):
        for relative in DOCUMENTS:
            with self.subTest(document=relative):
                text = (ROOT / relative).read_text(encoding="utf-8")
                self.assertIn('<a id="zh"></a>', text)
                self.assertIn('<a id="en"></a>', text)
                self.assertIn("## 中文", text)
                self.assertIn("## English", text)
                self.assertGreaterEqual(len(re.findall(r"\b[A-Za-z]{3,}\b", text)), 20)

    def test_every_skill_metadata_and_body_is_bilingual(self):
        catalog = SkillCatalog(ROOT / "skills")
        for name in SKILLS:
            with self.subTest(skill=name):
                metadata = catalog.metadata(name)
                self.assertRegex(metadata.description, r"[\u4e00-\u9fff]")
                self.assertRegex(metadata.description, r"[A-Za-z]")
                self.assertEqual(metadata.description.count("。"), 2)
                body = catalog.load_body(name)
                self.assertIn("## 中文", body)
                self.assertIn("## English", body)


if __name__ == "__main__":
    unittest.main()
