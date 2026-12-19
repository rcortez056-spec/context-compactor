"""The demo page embeds a copy of the example chat. Make sure it is the real one."""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class DemoTests(unittest.TestCase):
    def test_embedded_example_matches_the_example_file(self):
        with open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        m = re.search(r'<script type="application/json" id="example">(.*?)</script>', html, re.S)
        self.assertIsNotNone(m, "example block missing from docs/index.html")
        with open(os.path.join(ROOT, "examples", "support-agent-chat.json"), encoding="utf-8") as fh:
            self.assertEqual(json.loads(m.group(1)), json.load(fh))

    def test_the_generator_is_deterministic(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "examples"))
        import make_example
        with open(os.path.join(ROOT, "examples", "support-agent-chat.json"), encoding="utf-8") as fh:
            self.assertEqual(make_example.build(), json.load(fh))

    def test_demo_page_loads_the_shared_script(self):
        with open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8") as fh:
            self.assertIn('<script src="compactor.js"></script>', fh.read())
