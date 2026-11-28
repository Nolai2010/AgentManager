import json
import re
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
        self.images = []
        self.svg_attrs = {}
        self.svg_groups = []
        self.svg_paths = []
        self.svg_rectangles = 0
        self.skip_depth = 0
        self.text = []
        self.language = None

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "title"}:
            self.skip_depth += 1
        values = dict(attrs)
        if "id" in values:
            self.ids.add(values["id"])
        if tag == "html":
            self.language = values.get("lang")
        if tag == "a":
            self.links.append(values.get("href", ""))
        if tag == "img":
            self.images.append(values.get("src", ""))
        if tag == "svg":
            self.svg_attrs = values
        elif tag == "g" and self.svg_attrs:
            self.svg_groups.append(values)
        elif tag == "path" and self.svg_attrs:
            self.svg_paths.append(values)
        elif tag == "rect" and self.svg_attrs:
            self.svg_rectangles += 1
        if tag in {"script", "img", "link"}:
            source = values.get("src") or values.get("href") or ""
            if source.startswith(("http://", "https://", "//")):
                self.external_assets.append(source)

    def handle_endtag(self, tag):
        if tag in {"script", "style", "title"}:
            self.skip_depth -= 1

    def handle_data(self, data):
        if self.skip_depth == 0:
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
        for phrase in (
            "AgentManager", "STRICT_SCHEMA", "JSON_SCHEMA", "VALIDATOR_RETRY", "API Key",
            "让 AI 生成的开发计划，在执行中被证明可靠", "不依赖 Agent Hooks", "keep_on_failure",
        ):
            self.assertIn(phrase, text)
        self.assertIn("https://github.com/Nolai2010/AgentManager", parser.links)

    def test_brand_uses_the_knockout_svg_icon(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / "official-website" / "index.html").read_text(encoding="utf-8")
        parser = WebsiteParser()
        parser.feed(source)
        self.assertEqual(parser.images, ["favicon.svg"])
        self.assertNotIn(".brand-mark::", source)
        svg = WebsiteParser()
        svg.feed((root / "official-website" / "favicon.svg").read_text(encoding="utf-8"))
        self.assertEqual(svg.svg_attrs["viewbox"], "0 0 512.000000 512.000000")
        self.assertEqual(len(svg.svg_paths), 4)
        self.assertTrue(svg.svg_paths[0]["d"].startswith("M1555 3853"))
        self.assertEqual(svg.svg_groups[0]["fill"], "#c9f268")
        self.assertEqual(svg.svg_groups[0]["stroke"], "none")
        self.assertEqual(svg.svg_rectangles, 0)

    def test_chinese_uses_source_han_serif_without_changing_latin_fonts(self):
        path = Path(__file__).resolve().parents[1] / "official-website" / "index.html"
        source = path.read_text(encoding="utf-8")
        style = source.split("<style>", 1)[1].split("</style>", 1)[0]
        self.assertIn('@font-face', style)
        self.assertIn('local("Source Han Serif SC")', style)
        self.assertIn('local("Noto Serif SC")', style)
        self.assertIn('unicode-range:', style)
        self.assertIn('--display: "AgentManager Chinese", "STSong"', style)
        self.assertIn('--body: "AgentManager Chinese", "DengXian"', style)
        self.assertIn('--mono: "AgentManager Chinese", "Cascadia Code"', style)
        self.assertNotIn('@import', style)

    def test_website_has_a_persistent_language_switch(self):
        path = Path(__file__).resolve().parents[1] / "official-website" / "index.html"
        source = path.read_text(encoding="utf-8")
        self.assertIn('id="language-toggle"', source)
        self.assertIn("const translations", source)
        self.assertIn("originalText", source)
        self.assertIn("localStorage", source)
        self.assertIn("document.documentElement.dataset.lang", source)
        self.assertIn("document.documentElement.lang", source)
        style = source.split("<style>", 1)[1].split("</style>", 1)[0]
        language_rule = re.search(r"\.language-toggle\s*\{([^}]*)\}", style).group(1)
        self.assertRegex(language_rule, r"order:\s*3")

    def test_all_visible_chinese_has_an_english_translation(self):
        path = Path(__file__).resolve().parents[1] / "official-website" / "index.html"
        source = path.read_text(encoding="utf-8")
        parser = WebsiteParser()
        parser.feed(source)
        translations = json.loads(
            source.split("const translations = ", 1)[1].split(";\n    const ariaTranslations", 1)[0]
        )
        chinese = {
            " ".join(text.split())
            for text in parser.text
            if re.search(r"[\u3400-\u9fff]", text)
        }
        self.assertEqual(chinese - set(translations), set())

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
