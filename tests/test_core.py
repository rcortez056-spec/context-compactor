import copy
import unittest

from context_compactor import CompactError, check_facts, compact, estimate_tokens, message_tokens, total_tokens
from tests.helpers import msg, random_chat, random_options


def long_tool(n=2000):
    return "x" * n


def chat_with_old_facts():
    return [
        msg("system", "You are a support agent. Never refund more than $500."),
        msg("user", "Hi, I'm Dana Whitfield, customer CUS-8841. My order ORD-40117 arrived broken."),
        msg("assistant", "Sorry to hear that. Let me look."),
        msg("tool", long_tool(), name="lookup"),
        msg("assistant", "ORD-40117 cost $189 and was delivered March 4."),
        msg("user", "I need the refund before March 15 because I am closing the card."),
        msg("assistant", "Understood."),
        msg("user", "Thanks."),
        msg("assistant", "Anything else?"),
        msg("user", "No."),
        msg("assistant", "Goodbye."),
    ]


class TokenTests(unittest.TestCase):
    def test_estimate(self):
        self.assertEqual(estimate_tokens(""), 0)
        self.assertEqual(estimate_tokens("a"), 1)
        self.assertEqual(estimate_tokens("abcd"), 1)
        self.assertEqual(estimate_tokens("abcde"), 2)

    def test_message_and_total(self):
        m = msg("user", "abcdefgh")
        self.assertEqual(message_tokens(m), 2 + 4)
        self.assertEqual(total_tokens([m, m]), 12)

    def test_counts_characters_not_bytes(self):
        self.assertEqual(estimate_tokens("\U0001f600" * 4), 1)


class NoOpTests(unittest.TestCase):
    def test_under_budget_is_untouched(self):
        chat = chat_with_old_facts()
        r = compact(chat, 100000)
        self.assertEqual(r["messages"], chat)
        self.assertEqual(r["report"]["steps"], [])
        self.assertTrue(r["report"]["fits"])

    def test_empty_history(self):
        r = compact([], 100)
        self.assertEqual(r["messages"], [])
        self.assertTrue(r["report"]["fits"])


class ProtectionTests(unittest.TestCase):
    def test_system_and_recent_are_kept_verbatim(self):
        chat = chat_with_old_facts()
        r = compact(chat, 250, keep_last=3)
        out = r["messages"]
        self.assertEqual(out[0], chat[0])
        self.assertEqual(out[-3:], chat[-3:])

    def test_keep_last_zero(self):
        chat = chat_with_old_facts()
        r = compact(chat, 120, keep_last=0)
        self.assertEqual(r["report"]["protected"]["recent"], 0)

    def test_pinned_flag_and_pin_pattern(self):
        chat = chat_with_old_facts()
        chat[5]["pinned"] = True
        r = compact(chat, 250, keep_last=1, pins=["ORD-40117 cost"])
        contents = [m["content"] for m in r["messages"]]
        self.assertIn(chat[5]["content"], contents)
        self.assertIn(chat[4]["content"], contents)
        self.assertEqual(r["report"]["protected"]["pinned"], 2)

    def test_pin_pattern_is_case_insensitive(self):
        chat = chat_with_old_facts()
        r = compact(chat, 250, keep_last=1, pins=["march 15"])
        self.assertIn(chat[5]["content"], [m["content"] for m in r["messages"]])

    def test_extra_keys_survive(self):
        chat = [msg("system", "s"), msg("tool", "t", name="lookup", tool_call_id="c1")]
        r = compact(chat, 1000)
        self.assertEqual(r["messages"][1]["tool_call_id"], "c1")


class DedupeTests(unittest.TestCase):
    def test_keeps_the_latest_copy(self):
        chat = [
            msg("user", "Same question here."),
            msg("assistant", "Answer one is long enough to take up some room in the history."),
            msg("user", "same   question here."),
            msg("assistant", "tail"),
        ]
        r = compact(chat, 25, keep_last=1)
        steps = {s["name"]: s for s in r["report"]["steps"]}
        self.assertEqual(steps["dedupe"]["messages"], 1)
        self.assertEqual(r["report"]["messages"][0]["state"], "duplicate")
        self.assertNotEqual(r["report"]["messages"][2]["state"], "duplicate")

    def test_role_matters(self):
        chat = [msg("user", "ping ping ping"), msg("assistant", "ping ping ping"), msg("user", "end")]
        r = compact(chat, 9, keep_last=1)
        self.assertNotIn("dedupe", [s["name"] for s in r["report"]["steps"]])

    def test_protected_duplicates_are_kept(self):
        chat = [msg("system", "rule rule"), msg("system", "rule rule"), msg("user", "hi there friend")]
        r = compact(chat, 5)
        self.assertEqual(len([m for m in r["messages"] if m["role"] == "system" and m["content"] == "rule rule"]), 2)

    def test_empty_messages_are_not_deduped(self):
        chat = [msg("user", ""), msg("user", ""), msg("assistant", "x" * 400), msg("user", "end")]
        r = compact(chat, 20, keep_last=1)
        self.assertNotEqual(r["report"]["messages"][0]["state"], "duplicate")


class TruncateTests(unittest.TestCase):
    def test_long_tool_output_is_cut_in_the_middle(self):
        body = "HEAD" + "m" * 3000 + "TAIL"
        chat = [msg("tool", body), msg("user", "ok")]
        r = compact(chat, 300, keep_last=1, max_tool_chars=100)
        cut = r["messages"][0]["content"]
        self.assertTrue(cut.startswith("HEAD"))
        self.assertTrue(cut.endswith("TAIL"))
        self.assertIn("chars cut", cut)
        self.assertLess(len(cut), 160)
        self.assertEqual(r["report"]["messages"][0]["state"], "truncated")

    def test_other_roles_are_not_cut(self):
        chat = [msg("assistant", "y" * 3000), msg("user", "ok")]
        r = compact(chat, 300, keep_last=1, max_tool_chars=100)
        self.assertNotIn("truncate", [s["name"] for s in r["report"]["steps"]])

    def test_function_role_counts_as_tool(self):
        chat = [msg("function", "z" * 3000), msg("user", "ok")]
        r = compact(chat, 300, keep_last=1, max_tool_chars=100)
        self.assertIn("truncate", [s["name"] for s in r["report"]["steps"]])

    def test_runs_only_when_needed(self):
        chat = [msg("tool", "q" * 3000), msg("user", "ok")]
        r = compact(chat, 100000, keep_last=1, max_tool_chars=100)
        self.assertEqual(r["messages"][0]["content"], "q" * 3000)


class SummarizeTests(unittest.TestCase):
    def test_old_messages_become_one_summary(self):
        chat = chat_with_old_facts()
        r = compact(chat, 160, keep_last=3)
        out = r["messages"]
        self.assertEqual(out[0], chat[0])
        self.assertTrue(out[1]["content"].startswith("[Compacted:"))
        self.assertEqual(sum(1 for m in out if m["content"].startswith("[Compacted:")), 1)
        self.assertTrue(r["report"]["fits"])
        self.assertLessEqual(total_tokens(out), 160)

    def test_summary_keeps_high_signal_sentences(self):
        r = compact(chat_with_old_facts(), 200, keep_last=3)
        summary = r["messages"][1]["content"]
        self.assertIn("ORD-40117", summary)
        self.assertIn("$189", summary)
        self.assertIn("March 15", summary)

    def test_summary_role_option(self):
        r = compact(chat_with_old_facts(), 160, keep_last=3, summary_role="user")
        self.assertEqual(r["messages"][1]["role"], "user")

    def test_repeated_sentences_are_listed_once(self):
        chat = [msg("user", "Remember the deadline is March 15.")] * 1 + [
            msg("assistant", "Remember the deadline is March 15. " + "filler words here. " * 30),
            msg("user", "end"),
        ]
        r = compact(chat, 40, keep_last=1)
        self.assertEqual(r["messages"][0]["content"].count("deadline is March 15"), 1)

    def test_tool_noise_ranks_below_human_lines(self):
        chat = [
            msg("tool", '{"order_id": "ORD-1",\n"sku": "SKU-2"}\n' * 20),
            msg("user", "The deadline is March 15 and the limit is $500."),
            msg("user", "end"),
        ]
        r = compact(chat, 40, keep_last=1)
        summary = r["messages"][0]["content"]
        self.assertIn("deadline is March 15", summary)
        self.assertNotIn("order_id", summary)

    def test_nothing_fits_means_no_summary_not_an_overrun(self):
        chat = [msg("user", "a " * 400), msg("assistant", "b " * 400), msg("user", "last one")]
        r = compact(chat, 12, keep_last=1)
        self.assertTrue(r["report"]["fits"])
        self.assertLessEqual(total_tokens(r["messages"]), 12)


class FitTests(unittest.TestCase):
    def test_protected_alone_over_budget_reports_no_fit(self):
        chat = [msg("system", "s" * 4000), msg("user", "hello")]
        r = compact(chat, 50)
        self.assertFalse(r["report"]["fits"])
        self.assertEqual(r["messages"][0]["content"], "s" * 4000)
        self.assertFalse(any(m["content"].startswith("[Compacted") for m in r["messages"]))

    def test_after_tokens_matches_output(self):
        r = compact(chat_with_old_facts(), 200)
        self.assertEqual(r["report"]["after_tokens"], total_tokens(r["messages"]))
        self.assertEqual(r["report"]["after_messages"], len(r["messages"]))


class FactTests(unittest.TestCase):
    def test_check_facts_is_case_insensitive(self):
        out = check_facts([msg("user", "The Deadline is March 15")], ["deadline", "april"])
        self.assertEqual(out, {"kept": ["deadline"], "lost": ["april"]})

    def test_report_lists_lost_facts(self):
        r = compact(chat_with_old_facts(), 90, keep_last=1, checks=["March 15", "Dana Whitfield"])
        self.assertEqual(set(r["report"]["facts"]["kept"]) | set(r["report"]["facts"]["lost"]),
                         {"March 15", "Dana Whitfield"})


class InputTests(unittest.TestCase):
    def bad(self, *args, **kw):
        with self.assertRaises(CompactError):
            compact(*args, **kw)

    def test_rejects_bad_input(self):
        ok = [msg("user", "hi")]
        self.bad("nope", 10)
        self.bad([1], 10)
        self.bad([{"content": "x"}], 10)
        self.bad([{"role": "user", "content": ["block"]}], 10)
        self.bad(ok, 0)
        self.bad(ok, True)
        self.bad(ok, 10, keep_last=-1)
        self.bad(ok, 10, max_tool_chars=5)
        self.bad(ok, 10, pins=["("])


class StabilityTests(unittest.TestCase):
    def test_input_is_not_mutated(self):
        chat = chat_with_old_facts()
        snapshot = copy.deepcopy(chat)
        compact(chat, 150, keep_last=2)
        self.assertEqual(chat, snapshot)

    def test_deterministic(self):
        chat = chat_with_old_facts()
        self.assertEqual(compact(chat, 150), compact(chat, 150))

    def test_compacting_twice_never_grows(self):
        first = compact(chat_with_old_facts(), 200)
        second = compact(first["messages"], 200)
        self.assertLessEqual(total_tokens(second["messages"]), total_tokens(first["messages"]))
        self.assertTrue(second["report"]["fits"])

    def test_random_chats_never_crash_and_respect_the_budget(self):
        for seed in range(300):
            chat = random_chat(seed)
            opts = random_options(seed)
            r = compact(chat, **opts)
            rep = r["report"]
            self.assertEqual(rep["after_tokens"], total_tokens(r["messages"]), seed)
            if rep["fits"]:
                self.assertLessEqual(rep["after_tokens"], opts["budget"], seed)
            else:
                protected = [m for m, s in zip(chat, rep["messages"]) if s["state"] == "protected"]
                self.assertGreater(total_tokens(protected), opts["budget"] - 1, seed)
            for s in rep["messages"]:
                if s["state"] == "protected":
                    self.assertIn(chat[s["index"]], r["messages"], seed)
            # a summary is only ever left out when even the shortest one would not fit
            ran = [st for st in rep["steps"] if st["name"] == "summarize"]
            if ran and not any(m["content"].startswith("[Compacted:") for m in r["messages"]):
                protected = [m for m, s in zip(chat, rep["messages"]) if s["state"] == "protected"]
                shortest = estimate_tokens("[Compacted: %d earlier messages dropped]" % ran[0]["messages"]) + 4
                self.assertGreater(total_tokens(protected) + shortest, opts["budget"], seed)


if __name__ == "__main__":
    unittest.main()
