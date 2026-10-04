"""An agent's verdict, written into its pending row: ``rfc review``.

The command is the guard for "never a human's row", so most of what is
here is refusals: each one exits 2 and leaves both files and the
store's history as they were. The rest is what a write keeps — every
other key byte for byte, every other row in value, a human's words in
theirs — and what its commit carries.
"""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rfc_store import ANSWER, Store, reviewer  # noqa: E402

NAME = "RFC001-a-question"

# Two perspectives to review, beside the human who answers later.
ROWS = [reviewer(),
        reviewer("user", "agent", "optional"),
        reviewer("engineering", "agent", "optional")]


def files(store: Store, name: str = NAME) -> tuple[str, str]:
    directory = store.rfcs / name
    return ((directory / "00-meta.yml").read_text(encoding="utf-8"),
            (directory / "10-body.md").read_text(encoding="utf-8"))


def rows(store: Store, name: str = NAME) -> list:
    return yaml.safe_load(files(store, name)[0])["reviewers"]


def review(store: Store, perspective: str = "user",
           verdict: str = "accept",
           comment: str = "Answer 2 decided it.",
           rfc_id: str = "RFC001") -> tuple[int, str, str]:
    return store.run("rfc", "review", rfc_id, "--perspective",
                     perspective, "--verdict", verdict, "--comment",
                     comment)


def reviewed_store(test: unittest.TestCase, **changed) -> Store:
    store = Store(test, git=True)
    store.rfc("RFC001", **{"reviewers": ROWS, **changed})
    store.commit("one RFC")
    return store


class FillsOnePendingRowTest(unittest.TestCase):

    def test_the_row_gets_the_verdict_the_comment_and_todays_date(self):
        store = reviewed_store(self)
        before = date.today()

        code, output, errors = review(store, comment="Answer 2: no loss.")

        after = date.today()
        self.assertEqual(0, code, errors)
        user = rows(store)[1]
        self.assertEqual("accept", user["verdict"])
        self.assertEqual("Answer 2: no loss.", user["comment"].strip())
        self.assertIn(user["date"], (before, after))
        self.assertIn("RFC001: user (agent) pending -> accept", output)

    def test_every_other_row_keeps_its_values(self):
        store = reviewed_store(self)

        review(store)

        after = rows(store)
        self.assertEqual([ROWS[0], ROWS[2]], [after[0], after[2]])
        self.assertEqual(3, len(after))

    def test_a_human_and_an_agent_of_one_perspective_fill_the_agent(self):
        store = reviewed_store(self, reviewers=[
            reviewer("user", "human", "optional"),
            reviewer("user", "agent", "optional")])

        code, _, errors = review(store, verdict="reject")

        self.assertEqual(0, code, errors)
        human, agent = rows(store)
        self.assertEqual(reviewer("user", "human", "optional"), human)
        self.assertEqual("reject", agent["verdict"])

    def test_an_agents_accept_may_name_its_option(self):
        store = reviewed_store(self)

        code, output, errors = store.run(
            "rfc", "review", "RFC001", "--perspective", "user",
            "--verdict", "accept", "--option", "B", "--comment", "Fine.")

        self.assertEqual(0, code, errors)
        self.assertEqual("B", rows(store)[1]["option"])
        self.assertIn("pending -> accept B", output)

    def test_an_option_on_a_reject_is_refused(self):
        store = reviewed_store(self)
        before = files(store)

        code, _, errors = store.run(
            "rfc", "review", "RFC001", "--perspective", "user",
            "--verdict", "reject", "--option", "A", "--comment", "No.")

        self.assertEqual(2, code)
        self.assertIn("only an accept names an option", errors)
        self.assertEqual(before, files(store))

    def test_a_draft_is_reviewed_too(self):
        store = reviewed_store(self, state="draft")

        code, _, errors = review(store)

        self.assertEqual(0, code, errors)


class RefusalsWriteNothingTest(unittest.TestCase):
    """Every refusal: exit 2, both files and the history as they were."""

    def assertRefused(self, store: Store, *arguments,
                      said: str = "", **named) -> str:
        before = files(store)
        head = store.git("rev-parse", "HEAD")

        code, output, errors = review(store, *arguments, **named)

        self.assertEqual(2, code, errors)
        self.assertEqual("", output)
        self.assertEqual(before, files(store))
        self.assertEqual(head, store.git("rev-parse", "HEAD"))
        self.assertEqual("", store.git("status", "--porcelain"))
        self.assertIn(said, errors)
        return errors

    def test_pending_is_not_a_verdict_a_review_gives(self):
        self.assertRefused(reviewed_store(self), verdict="pending",
                           said="'pending' is not a verdict")

    def test_a_verdict_outside_the_set_is_refused(self):
        self.assertRefused(reviewed_store(self), verdict="maybe",
                           said="a review gives questions, accept, "
                                "reject")

    def test_an_empty_comment_is_refused(self):
        self.assertRefused(reviewed_store(self), comment="  \n",
                           said="a verdict needs a comment")

    def test_an_unknown_perspective_is_refused(self):
        errors = self.assertRefused(reviewed_store(self),
                                    perspective="security",
                                    said="RFC001 has no security row")

        self.assertIn("its pending agent rows: engineering, user", errors)

    def test_two_pending_rows_of_one_perspective_are_refused(self):
        store = reviewed_store(self, reviewers=[
            reviewer("user", "agent", "optional"),
            reviewer("user", "agent", "required")])

        self.assertRefused(store, said="2 pending agent rows for user")

    def test_a_state_other_than_draft_or_proposed_is_refused(self):
        for state in ("accepted", "rejected", "superseded", "stale",
                      "withdrawn"):
            with self.subTest(state=state):
                store = reviewed_store(self, state=state, answer=ANSWER)

                self.assertRefused(store, said=f"RFC001 is {state}")

    def test_a_write_leaving_an_error_in_the_rfc_is_refused(self):
        store = reviewed_store(self, blocks=["F999"])

        self.assertRefused(store, said="would have 1 error after this "
                                       "verdict")


class NeverAHumansRowTest(unittest.TestCase):

    def test_a_human_row_is_refused_whatever_its_verdict(self):
        for verdict in ("pending", "questions", "accept", "reject"):
            with self.subTest(verdict=verdict):
                store = reviewed_store(self, reviewers=[
                    reviewer(verdict=verdict),
                    reviewer("user", "agent", "optional")])
                before = files(store)
                head = store.git("rev-parse", "HEAD")

                code, output, errors = review(store,
                                              perspective="maintainer")

                self.assertEqual(2, code)
                self.assertIn("RFC001's maintainer row is a human's",
                              errors)
                self.assertEqual(before, files(store))
                self.assertEqual(head, store.git("rev-parse", "HEAD"))


class AFilledRowStaysTest(unittest.TestCase):

    def test_a_second_review_is_refused_and_the_reject_survives(self):
        store = reviewed_store(self)
        review(store, verdict="reject", comment="Answer 1 fails.")
        before = files(store)

        code, _, errors = review(store, verdict="accept")

        self.assertEqual(2, code)
        self.assertIn("RFC001's user (agent) row already says reject",
                      errors)
        self.assertIn("a new pending row from the lead", errors)
        self.assertEqual(before, files(store))
        self.assertEqual("reject", rows(store)[1]["verdict"])


# A header as a person writes one: comments, a quoted title, a folded
# why, a human's words in a block, a date the loader reads as a date.
HAND_WRITTEN = """\
# Asked by a user on 2026-09-30.
id: RFC001
title: "Keep deleted notes: for how long?"
why: >-
  Users lose notes they deleted by mistake,
  and nothing brings them back.
signals: [users-affected]
state: proposed
tasks:
  - F001
blocks: [F001]
related: []
options:
  - key: A
    summary: Thirty days
    gains: "Notes come back."
    costs: Storage.
  - key: B
    summary: Forever
    gains: Nothing is lost.
    costs: More storage.
recommendation: A   # the lead's
reviewers:
  - perspective: maintainer
    kind: human
    role: required
    verdict: questions
    date: 2026-10-01
    comment: |
      "Thirty" is a guess: what do other apps do?
      And who pays for it — me?
    recorded_by: lead
  - perspective: user
    kind: agent
    role: optional
    verdict: pending
  - perspective: cost
    kind: agent
    role: optional
    verdict: pending

# The answer comes from the maintainer.
answer:
becomes_artifact: []
"""

# A comment holding what a careless writer would break.
AWKWARD = ('Answer 2 decided it: "thirty" is what users expect.\n'
           "  # not a YAML comment\n"
           "Answer 3: 'single' quotes, a colon: and a - dash.")


class WhatAWriteKeepsTest(unittest.TestCase):

    def setUp(self):
        self.store = Store(self, git=True)
        self.store.raw(NAME, HAND_WRITTEN)
        self.store.commit("a hand-written RFC")
        self.code, self.output, self.errors = review(
            self.store, comment=AWKWARD)
        self.meta, _ = files(self.store)

    def test_it_succeeds(self):
        self.assertEqual(0, self.code, self.errors)

    def test_every_line_outside_the_reviewers_block_is_unchanged(self):
        def outside(text: str) -> tuple[list[str], list[str]]:
            lines = text.splitlines(keepends=True)
            start = lines.index("reviewers:\n")
            end = lines.index("# The answer comes from the maintainer.\n")
            return lines[:start], lines[end - 1:]

        self.assertEqual(outside(HAND_WRITTEN), outside(self.meta))

    def test_the_other_rows_keep_their_values(self):
        before = yaml.safe_load(HAND_WRITTEN)["reviewers"]
        after = rows(self.store)

        self.assertEqual([before[0], before[2]], [after[0], after[2]])

    def test_the_humans_words_read_back_unchanged(self):
        human = rows(self.store)[0]

        self.assertEqual('"Thirty" is a guess: what do other apps do?\n'
                         "And who pays for it — me?\n", human["comment"])

    def test_a_comment_with_quotes_and_line_breaks_reads_back(self):
        written = rows(self.store)[1]["comment"]

        self.assertEqual(AWKWARD, written.rstrip("\n"))

    def test_the_comment_is_written_as_a_block(self):
        self.assertIn("    comment: |", self.meta)

    def test_rfc_check_reports_nothing_new_for_it(self):
        _, checked, _ = self.store.run("rfc", "check")

        self.assertEqual("1 RFC read: 0 errors, 0 warnings\n", checked)


class TheCommitTest(unittest.TestCase):

    def test_it_carries_the_header_and_the_body_and_nothing_else(self):
        store = Store(self, git=True)
        store.rfc("RFC001", reviewers=ROWS)
        store.rfc("RFC002", slug="another", reviewers=ROWS)
        store.commit("two RFCs")
        (store.rfcs / NAME / "10-body.md").write_text(
            "# Body\n\n# Reviews\n\n### user (agent)\n\n1. Fine.\n",
            encoding="utf-8")
        other = store.rfcs / "RFC002-another"
        (other / "10-body.md").write_text("# Staged\n", encoding="utf-8")
        store.git("add", str(other / "10-body.md"))
        (other / "00-meta.yml").write_text("id: RFC002\n",
                                           encoding="utf-8")

        code, output, errors = review(store)

        self.assertEqual(0, code, errors)
        committed = store.git("show", "--name-only", "--format=",
                              "HEAD").splitlines()
        self.assertEqual([f"rfcs/{NAME}/00-meta.yml",
                          f"rfcs/{NAME}/10-body.md"], sorted(committed))
        self.assertEqual("rfcs/RFC002-another/10-body.md",
                         store.git("diff", "--cached", "--name-only"))
        self.assertEqual("rfcs/RFC002-another/00-meta.yml",
                         store.git("diff", "--name-only"))
        self.assertIn("  carried 00-meta.yml, 10-body.md\n", output)
        self.assertIn("  left nothing\n", output)

    def test_its_subject_names_the_perspective_and_the_rfc(self):
        store = reviewed_store(self)

        review(store)

        self.assertEqual("chore(roadmap): user review of RFC001",
                         store.git("log", "-1", "--format=%s"))
        self.assertEqual("roady", store.git("log", "-1", "--format=%an"))


if __name__ == "__main__":
    unittest.main()
