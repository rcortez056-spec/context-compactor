"""The browser demo runs docs/compactor.js. This test makes sure it is the same
algorithm as the Python package: random chats go through both, and the results
must be identical down to the last character.

Skipped when Node is not installed (CI has it)."""
import json
import os
import shutil
import subprocess
import unittest

from context_compactor import CompactError, compact
from tests.helpers import msg, random_chat, random_options
from tests.test_core import chat_with_old_facts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")


def run_node(cases):
    proc = subprocess.run(
        [NODE, os.path.join(ROOT, "tests", "js_runner.js")],
        input=json.dumps(cases, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return json.loads(proc.stdout)


def python_result(case):
    try:
        o = dict(case["options"])
        return json.loads(json.dumps(compact(case["messages"], **o), ensure_ascii=False))
    except CompactError as exc:
        return {"error": str(exc)}


@unittest.skipUnless(NODE, "node is not installed")
class ParityTests(unittest.TestCase):
    def check(self, cases):
        js = run_node(cases)
        for i, case in enumerate(cases):
            self.assertEqual(python_result(case), js[i], "case %d" % i)

    def test_random_chats(self):
        cases = []
        for seed in range(400):
            cases.append({"messages": random_chat(seed), "options": random_options(seed)})
        self.check(cases)

    def test_example_chat_at_several_budgets(self):
        with open(os.path.join(ROOT, "examples", "support-agent-chat.json"), encoding="utf-8") as fh:
            chat = json.load(fh)
        cases = []
        for budget in (300, 450, 700, 1000, 1500, 2500, 6000):
            cases.append({"messages": chat, "options": {
                "budget": budget, "keep_last": 4, "pins": ["closing that card"],
                "max_tool_chars": 600, "summary_role": "system",
                "checks": ["ORD-40117", "dana.w@example.com", "$189"]}})
        self.check(cases)

    def test_unicode_and_emoji(self):
        chat = [
            msg("user", "Caf\u00e9 \u65e5\u672c\u8a9e \U0001f600 deadline is March 15 for ORD-40117. " * 12),
            msg("tool", "\U0001f600" * 900),
            msg("assistant", "Na\u00efve answer. " * 20),
            msg("user", "end"),
        ]
        self.check([{"messages": chat, "options": {"budget": b, "keep_last": 1, "pins": [],
                                                  "max_tool_chars": 100, "summary_role": "system",
                                                  "checks": ["March 15"]}} for b in (60, 120, 300)])

    def test_bad_input_gives_the_same_error(self):
        bad = [
            {"messages": [{"role": "user", "content": 5}], "options": {"budget": 10}},
            {"messages": [msg("user", "x")], "options": {"budget": 0}},
            {"messages": [msg("user", "x")], "options": {"budget": 10, "keep_last": -1}},
            {"messages": [msg("user", "x")], "options": {"budget": 10, "max_tool_chars": 5}},
            {"messages": [{"content": "x"}], "options": {"budget": 10}},
        ]
        self.check(bad)

    def test_the_support_chat_helper_chat(self):
        self.check([{"messages": chat_with_old_facts(),
                     "options": {"budget": b, "keep_last": 3, "pins": [], "max_tool_chars": 600,
                                 "summary_role": "system", "checks": []}} for b in (100, 200, 400, 800)])


if __name__ == "__main__":
    unittest.main()
