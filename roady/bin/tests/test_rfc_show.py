"""What the maintainer reads: ``rfc waiting`` and ``rfc show``.

The layout is the contract here, so the tests read the printed text:
the order of its parts, the counts without ids, the marks in the
options, and that nothing written in a header is lost on the way out.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rfc_store import (  # noqa: E402
    ANSWER,
    PROJECT,
    Store,
    human_accept,
    reviewer,
    run_in,
)

# An id of any kind the store knows: a task's, a record's, an RFC's.
ANY_ID = re.compile(r"\b[A-Z]+-?[0-9]+\b")


def show(store: Store, rfc_id: str = "RFC001") -> str:
    code, output, errors = store.run("rfc", "show", rfc_id)
    if code != 0:
        raise AssertionError(errors)
    return output


class WaitingTest(unittest.TestCase):

    def test_only_proposed_rfcs_a_human_has_not_answered_are_listed(self):
        store = Store(self, tasks=("F001", "F002", "F003"))
        store.rfc("RFC001", slug="waits", blocks=["F001", "F002"])
        store.rfc("RFC002", slug="a-draft", state="draft")
        for number, verdict in ((3, "questions"), (4, "accept"),
                                (5, "reject")):
            store.rfc(f"RFC00{number}", slug=verdict,
                      reviewers=[reviewer(verdict=verdict)])
        store.rfc("RFC006", slug="agents-only",
                  reviewers=[reviewer("engineering", "agent")])
        store.rfc("RFC010", slug="waits-too", title="Also waits",
                  blocks=["F003"],
                  reviewers=[reviewer("engineering", "agent", "optional",
                                      "accept"),
                             reviewer(role="optional")])

        code, output, _ = store.run("rfc", "waiting")

        self.assertEqual(0, code)
        self.assertEqual(
            "RFC001  blocks 2 tasks  Keep deleted notes\n"
            "RFC010  blocks 1 task   Also waits\n", output)

    def test_nothing_waiting_is_one_line_and_exit_0(self):
        store = Store(self)
        store.rfc("RFC001", state="draft")

        code, output, _ = store.run("rfc", "waiting")

        self.assertEqual(0, code)
        self.assertEqual("no proposed RFC waits for a human reviewer\n",
                         output)

    def test_an_unreadable_header_is_said_on_stderr(self):
        store = Store(self)
        store.raw("RFC001-broken", "id: [unclosed\n")
        store.rfc("RFC002")

        code, output, errors = store.run("rfc", "waiting")

        self.assertEqual(0, code)
        self.assertIn("RFC002", output)
        self.assertIn("1 RFC header could not be read", errors)


class TheLayoutTest(unittest.TestCase):

    def setUp(self):
        code, self.output, errors = run_in(PROJECT, "rfc", "show",
                                           "RFC001")
        self.assertEqual(0, code, errors)
        self.lines = self.output.splitlines()

    def test_the_parts_come_in_the_fixed_order(self):
        starts = [self.output.index(part) for part in (
            "RFC001  Keep deleted notes for thirty days",
            "why     Users lose notes",
            "proposed · blocks 2 tasks · 2 related records",
            "\nReviewers\n",
            "\nOptions\n")]

        self.assertEqual(sorted(starts), starts)

    def test_the_counts_line_carries_no_id(self):
        counts = self.lines[2]

        self.assertEqual("proposed · blocks 2 tasks · 2 related records",
                         counts)
        self.assertIsNone(ANY_ID.search(counts))

    def test_the_recommendation_is_marked_in_the_options(self):
        options = self.output[self.output.index("\nOptions\n"):]

        self.assertIn("\n  A (rec)  Thirty days\n", options)
        self.assertIn("\n  B        Forever\n", options)

    def test_a_reviewer_reads_perspective_and_kind(self):
        self.assertIn("  maintainer (human)   required  pending\n",
                      self.output)
        self.assertIn("  engineering (agent)  optional  accept "
                      "2026-10-04  Storage cost is small.", self.output)

    def test_every_line_of_a_comment_is_kept(self):
        first = next(line for line in self.lines
                     if "Storage cost is small." in line)
        second = self.lines[self.lines.index(first) + 1]

        self.assertTrue(first.endswith('"Thirty days" is what the'))
        self.assertEqual("other note apps do, so nobody has to learn it.",
                         second.strip())
        self.assertEqual(first.index("Storage"), second.index("other"))

    def test_nothing_needs_attention_for_a_proposed_rfc_with_a_human(self):
        self.assertNotIn("Needs attention", self.output)


class NeedsAttentionTest(unittest.TestCase):

    def test_accepted_with_a_human_and_an_agent_needs_no_attention(self):
        store = Store(self)
        store.rfc("RFC001", state="accepted", answer=ANSWER,
                  reviewers=[human_accept(),
                             reviewer("engineering", "agent", "optional",
                                      "accept")])

        self.assertNotIn("Needs attention", show(store))

    def test_proposed_with_only_agents_needs_no_attention(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[
            reviewer("engineering", "agent", "required", "accept")])

        self.assertNotIn("Needs attention", show(store))

    def test_accepted_with_only_agents_says_so_between_the_tables(self):
        code, output, _ = run_in(PROJECT, "rfc", "show", "RFC002")

        self.assertEqual(0, code)
        self.assertIn("\n\nNeeds attention\n"
                      "  accepted without a human reviewer\n\n"
                      "Options\n", output)
        self.assertLess(output.index("Reviewers"),
                        output.index("Needs attention"))

    def test_the_chosen_option_is_marked(self):
        _, output, _ = run_in(PROJECT, "rfc", "show", "RFC002")

        self.assertIn("  A (rec, chosen)  By title\n", output)

    def test_accepted_with_a_human_needs_no_attention(self):
        store = Store(self)
        store.rfc("RFC001", state="accepted", answer=ANSWER,
                  reviewers=[human_accept()])

        self.assertNotIn("Needs attention", show(store))

    def test_an_error_finding_is_listed_and_a_warning_is_not(self):
        store = Store(self)
        store.rfc("RFC001", blocks=["F999"], signals=["shiny"])

        output = show(store)

        self.assertIn("Needs attention\n  blocks[1] names F999, which is "
                      "not on the board\n", output)
        self.assertNotIn("shiny", output)


class NothingIsCutTest(unittest.TestCase):

    def test_long_and_multi_line_values_print_whole(self):
        store = Store(self)
        long = "a gain " * 40
        store.rfc("RFC001", options=[
            {"key": "A", "summary": "One", "gains": long.strip(),
             "costs": "first line\nsecond line\nthird line"},
            {"key": "B", "summary": "Two", "gains": "g", "costs": "c"}])

        output = show(store)

        self.assertIn(long.strip(), output)
        for line in ("first line", "second line", "third line"):
            self.assertIn(f"{line}\n", output)


if __name__ == "__main__":
    unittest.main()
