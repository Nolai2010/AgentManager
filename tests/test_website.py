import unittest
from html.parser import HTMLParser
from pathlib import Path

import yaml


class WebsiteParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []
        self.external_assets = []
        self.text = []
        self.language = None

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.add(values["id"])
        if tag == "html":
            self.language = values.get("lang")
        if tag == "a":
            self.links.append(values.get("href", ""))
        if tag in {"script", "img", "link"}:
            source = values.get("src") or values.get("href") or ""
            if source.startswith(("http://", "https://", "//")):
                self.external_assets.append(source)

    def handle_data(self, data):
        self.text.append(data)


class WebsiteTests(unittest.TestCase):
    def test_official_website_is_self_contained_and_complete(self):
        path = Path(__file__).resolve().parents[1] / "official-website" / "index.html"
        self.assertTrue(path.is_file())
        parser = WebsiteParser()
        parser.feed(path.read_text(encoding="utf-8"))
        text = "".join(parser.text)
        self.assertEqual(parser.language, "zh-CN")
        self.assertEqual(parser.external_assets, [])
        self.assertTrue({"workflow", "modes", "privacy", "roadmap"}.issubset(parser.ids))
        for phrase in ("AgentManager", "STRICT_SCHEMA", "JSON_SCHEMA", "VALIDATOR_RETRY", "API Key", "第二阶段"):
            self.assertIn(phrase, text)
        self.assertIn("https://github.com/Nolai2010/AgentManager", parser.links)

    def test_pages_workflow_deploys_only_the_official_website(self):
        path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "pages.yml"
        self.assertTrue(path.is_file())
        workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        self.assertEqual(workflow["on"]["push"]["branches"], ["main"])
        self.assertIn("workflow_dispatch", workflow["on"])
        self.assertEqual(workflow["permissions"], {
            "contents": "read",
            "pages": "write",
            "id-token": "write",
        })
        job = workflow["jobs"]["deploy"]
        self.assertEqual(job["environment"]["name"], "github-pages")
        steps = job["steps"]
        upload = next(step for step in steps if step.get("uses", "").startswith("actions/upload-pages-artifact@"))
        self.assertEqual(upload["with"]["path"], "official-website/")
        self.assertTrue(any(step.get("uses", "").startswith("actions/deploy-pages@") for step in steps))


if __name__ == "__main__":
    unittest.main()
