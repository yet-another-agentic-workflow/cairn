"""How often an agent's review changed an outcome: ``rfc outcomes``.

The count decides whether reviews stay, so its definition is what is
tested, case by case: what counts as reviewed, what as changed, and
that one RFC is counted once whatever made it changed.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rfc_store import ANSWER, Store, reviewer  # noqa: E402


def agent(verdict: str, perspective: str = "user") -> dict:
    return reviewer(perspective, "agent", "optional", verdict)


def answered(chosen: str) -> dict:
    return {**ANSWER, "chosen": chosen}


def outcomes(store: Store) -> tuple[int, str, str]:
    return store.run("rfc", "outcomes")


class WhatIsReviewedTest(unittest.TestCase):

    def test_no_agent_row_or_only_pending_ones_is_not_counted(self):
        store = Store(self)
        store.rfc("RFC001", slug="human-only",
                  reviewers=[reviewer(verdict="reject")])
        store.rfc("RFC002", slug="pending", reviewers=[agent("pending")])
        store.rfc("RFC003", slug="nobody", reviewers=[])

        code, output, _ = outcomes(store)

        self.assertEqual(0, code)
        self.assertEqual("0 reviewed · 0 changed\n", output)


class WhatIsChangedTest(unittest.TestCase):

    def test_a_mix_is_counted_line_by_line_and_in_total(self):
        store = Store(self)
        store.rfc("RFC001", slug="agent-reject",
                  reviewers=[agent("reject"), agent("accept", "cost")])
        store.rfc("RFC002", slug="other-answer", state="draft",
                  answer=answered("B"), reviewers=[agent("questions")])
        store.rfc("RFC003", slug="both", state="draft",
                  answer=answered("B"),
                  reviewers=[agent("reject"), agent("reject", "cost")])
        store.rfc("RFC004", slug="accept-same", answer=answered("A"),
                  reviewers=[agent("accept")])
        store.rfc("RFC005", slug="questions-none",
                  reviewers=[agent("questions")])
        store.rfc("RFC006", slug="human-reject",
                  reviewers=[reviewer(verdict="reject"), agent("accept")])
        store.rfc("RFC007", slug="not-reviewed",
                  answer=answered("B"), reviewers=[agent("pending")])

        code, output, errors = outcomes(store)

        self.assertEqual(0, code, errors)
        self.assertEqual(
            "RFC001  changed    agent reject: user\n"
            "RFC002  changed    answer B, recommended A\n"
            "RFC003  changed    agent reject: user, cost; "
            "answer B, recommended A\n"
            "RFC004  unchanged\n"
            "RFC005  unchanged\n"
            "RFC006  unchanged\n"
            "6 reviewed · 3 changed\n", output)

    def test_every_state_is_counted(self):
        store = Store(self)
        for number, state in enumerate(("draft", "proposed", "rejected",
                                        "withdrawn"), start=1):
            store.rfc(f"RFC00{number}", slug=state, state=state,
                      reviewers=[agent("reject")])

        _, output, _ = outcomes(store)

        self.assertTrue(output.endswith("4 reviewed · 4 changed\n"),
                        output)


class AnUnreadableHeaderTest(unittest.TestCase):

    def test_it_is_named_on_stderr_and_the_others_are_counted(self):
        store = Store(self, git=True)
        store.raw("RFC001-broken", "id: [unclosed\n")
        store.rfc("RFC002", reviewers=[agent("reject")])
        store.commit("one broken, one reviewed")
        head = store.git("rev-parse", "HEAD")

        code, output, errors = outcomes(store)

        self.assertEqual(0, code)
        self.assertIn("rfcs/RFC001-broken/00-meta.yml cannot be read",
                      errors)
        self.assertIn("not counted", errors)
        self.assertEqual("RFC002  changed    agent reject: user\n"
                         "1 reviewed · 1 changed\n", output)
        self.assertEqual(head, store.git("rev-parse", "HEAD"))
        self.assertEqual("", store.git("status", "--porcelain"))


if __name__ == "__main__":
    unittest.main()
