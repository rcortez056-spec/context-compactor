import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from context_compactor.cli import main
from tests.helpers import msg
from tests.test_core import chat_with_old_facts


def run(argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    ctx = [contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)]
    if stdin is not None:
        ctx.append(mock.patch("sys.stdin", io.StringIO(stdin)))
    with contextlib.ExitStack() as stack:
        for c in ctx:
            stack.enter_context(c)
        try:
            code = main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "chat.json")
        with open(self.path, "w") as fh:
            json.dump(chat_with_old_facts(), fh)

    def tearDown(self):
        self.dir.cleanup()

    def test_fits_exit_0(self):
        code, out, _ = run(["compact", self.path, "--budget", "300"])
        self.assertEqual(code, 0)
        self.assertIn("fits: yes", out)

    def test_lost_fact_exit_1(self):
        code, out, _ = run(["compact", self.path, "--budget", "80", "--keep-last", "1", "--check", "Anything else"])
        self.assertEqual(code, 1)
        self.assertIn("LOST: Anything else", out)

    def test_kept_fact_exit_0(self):
        code, out, _ = run(["compact", self.path, "--budget", "300", "--check", "ORD-40117"])
        self.assertEqual(code, 0)
        self.assertIn("kept 1 of 1", out)

    def test_not_fitting_exit_1(self):
        with open(self.path, "w") as fh:
            json.dump([msg("system", "s" * 4000), msg("user", "hi")], fh)
        code, out, _ = run(["compact", self.path, "--budget", "20"])
        self.assertEqual(code, 1)
        self.assertIn("fits: NO", out)

    def test_json_format_and_out_file(self):
        out_path = os.path.join(self.dir.name, "out.json")
        code, out, _ = run(["compact", self.path, "--budget", "200", "--format", "json", "--out", out_path])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(set(data), {"messages", "report"})
        with open(out_path) as fh:
            self.assertEqual(json.load(fh), data["messages"])

    def test_reads_stdin_and_wrapped_messages(self):
        payload = json.dumps({"messages": chat_with_old_facts()})
        code, out, _ = run(["compact", "-", "--budget", "300"], stdin=payload)
        self.assertEqual(code, 0)

    def test_pin_option(self):
        code, out, _ = run(["compact", self.path, "--budget", "250", "--keep-last", "1", "--pin", "March 15"])
        self.assertIn("1 pinned", out)

    def test_tokens_command(self):
        code, out, _ = run(["tokens", self.path])
        self.assertEqual(code, 0)
        self.assertGreater(int(out.strip()), 100)

    def test_usage_errors_exit_2(self):
        self.assertEqual(run(["compact", self.path])[0], 2)
        self.assertEqual(run(["compact", self.path, "--budget", "0"])[0], 2)
        self.assertEqual(run(["compact", self.path, "--budget", "10", "--pin", "("])[0], 2)
        code, _, err = run(["compact", os.path.join(self.dir.name, "missing.json"), "--budget", "10"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_bad_json_exit_2(self):
        with open(self.path, "w") as fh:
            fh.write("{not json")
        code, _, err = run(["compact", self.path, "--budget", "10"])
        self.assertEqual(code, 2)
        self.assertIn("not valid JSON", err)

    def test_wrong_shape_exit_2(self):
        with open(self.path, "w") as fh:
            json.dump({"foo": 1}, fh)
        self.assertEqual(run(["compact", self.path, "--budget", "10"])[0], 2)


if __name__ == "__main__":
    unittest.main()
