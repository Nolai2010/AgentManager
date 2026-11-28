import re
import unittest
from html.parser import HTMLParser
from pathlib import Path


class AccessibilityParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []
        self.buttons = []
        self.headings = []
        self.navs = []
        self.main = False
        self.current_button = None

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "img":
            self.images.append(values)
        elif tag == "button":
            self.current_button = {"attrs": values, "text": ""}
            self.buttons.append(self.current_button)
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.headings.append((tag, values.get("id")))
        elif tag == "nav":
            self.navs.append(values)
        elif tag == "main":
            self.main = "id" in values

    def handle_data(self, data):
        if self.current_button is not None:
            self.current_button["text"] += data

    def handle_endtag(self, tag):
        if tag == "button":
            self.current_button = None


def luminance(hex_color):
    values = [int(hex_color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    values = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in values]
    return 0.2126 * values[0] + 0.7152 * values[1] + 0.0722 * values[2]


def contrast(first, second):
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class WebsiteAccessibilityTests(unittest.TestCase):
    def setUp(self):
        self.source = (Path(__file__).resolve().parents[1] / "official-website" / "index.html").read_text(encoding="utf-8")
        self.parser = AccessibilityParser()
        self.parser.feed(self.source)

    def test_images_buttons_navigation_and_headings_have_basic_semantics(self):
        self.assertTrue(all("alt" in image for image in self.parser.images))
        self.assertTrue(all(button["text"].strip() or button["attrs"].get("aria-label") for button in self.parser.buttons))
        self.assertTrue(all(nav.get("aria-label") for nav in self.parser.navs))
        self.assertTrue(self.parser.main)
        self.assertEqual(sum(tag == "h1" for tag, _ in self.parser.headings), 1)

    def test_focus_and_print_styles_exist(self):
        self.assertIn(":focus-visible", self.source)
        self.assertIn("@media print", self.source)
        print_style = self.source.split("@media print", 1)[1]
        self.assertIn(".language-toggle", print_style)
        self.assertIn("display: none", print_style)

    def test_key_color_pairs_meet_wcag_aa(self):
        self.assertGreaterEqual(contrast("#111510", "#f1efe5"), 4.5)
        self.assertGreaterEqual(contrast("#5e655d", "#f1efe5"), 4.5)
        self.assertGreaterEqual(contrast("#111510", "#c9f268"), 4.5)
        self.assertGreaterEqual(contrast("#111510", "#ff6a3d"), 4.5)
        privacy_rule = re.search(r"\.privacy-title\s*\{([^}]*)\}", self.source).group(1)
        self.assertIn("color: var(--ink)", privacy_rule)


if __name__ == "__main__":
    unittest.main()
