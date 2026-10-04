"""The RFC format: the schema section, the loader, the checker, ``check``.

Each test writes RFCs that differ from a valid header in the one field
under test, into a temporary store carrying the fixture's schema, and
reads the answer through ``roady rfc check`` where the answer is the
command's — its exit code is the contract a lead scripts against.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rfc_store import (  # noqa: E402
    ANSWER,
    PROJECT,
    Store,
    human_accept,
    option,
    reviewer,
    run_in,
)
from roady_lib.rfc.checking import check  # noqa: E402
from roady_lib.rfc.loading import (  # noqa: E402
    board_ids,
    load_rfc_schema,
    load_rfcs,
    load_vocabulary,
)
from roady_lib.rfc.model import ERROR, WARNING  # noqa: E402


def findings_in(store: Store):
    """What the checker says about the store, by severity."""
    schema = load_rfc_schema(store.root)
    found = check(load_rfcs(store.root, schema), schema,
                  load_vocabulary(store.root, schema),
                  board_ids(store.root))
    errors = [finding.message for finding in found
              if finding.severity == ERROR]
    warnings = [finding.message for finding in found
                if finding.severity == WARNING]
    return errors, warnings


class TheFixtureHoldsTest(unittest.TestCase):

    def test_the_fixture_store_checks_clean(self):
        code, output, errors = run_in(PROJECT, "rfc", "check")

        self.assertEqual(0, code, output + errors)
        self.assertIn("4 RFCs read: 0 errors, 0 warnings", output)

    def test_a_valid_header_has_no_finding(self):
        store = Store(self)
        store.rfc("RFC001")

        self.assertEqual(([], []), findings_in(store))


class ClosedSetsAreErrorsTest(unittest.TestCase):

    def test_a_state_outside_the_set_is_an_error_and_exits_2(self):
        store = Store(self)
        store.rfc("RFC001", state="open")

        code, output, _ = store.run("rfc", "check")

        self.assertEqual(2, code)
        self.assertIn("state 'open' is not one of draft, proposed", output)

    def test_each_reviewer_closed_set_is_an_error(self):
        for field, value in (("kind", "robot"), ("role", "maybe"),
                             ("verdict", "yes")):
            with self.subTest(field=field):
                store = Store(self)
                store.rfc("RFC001",
                          reviewers=[reviewer(**{field: value})])

                code, output, _ = store.run("rfc", "check")

                self.assertEqual(2, code, output)
                self.assertIn(f"reviewers[1].{field} '{value}' is not "
                              f"one of", output)

    def test_an_empty_state_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", state=None)

        errors, _ = findings_in(store)

        self.assertIn("state is empty, and not one of draft, proposed, "
                      "accepted, rejected, superseded, stale, withdrawn",
                      errors)


class VocabularyWordsAreWarningsTest(unittest.TestCase):

    def test_a_signal_outside_the_vocabulary_warns_and_exits_0(self):
        store = Store(self)
        store.rfc("RFC001", signals=["shiny"])

        code, output, _ = store.run("rfc", "check")

        self.assertEqual(0, code, output)
        self.assertIn("warning", output)
        self.assertIn("signals[1] 'shiny' is not a word in "
                      "rfcs/vocabulary.yml signals", output)

    def test_a_perspective_outside_the_vocabulary_warns(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[reviewer(perspective="lawyer")])

        errors, warnings = findings_in(store)

        self.assertEqual([], errors)
        self.assertEqual(["reviewers[1].perspective 'lawyer' is not a "
                          "word in rfcs/vocabulary.yml perspectives"],
                         warnings)

    def test_an_absent_file_compares_no_word_and_says_so_once(self):
        store = Store(self, vocabulary=False)
        store.rfc("RFC001", signals=["shiny"])
        store.rfc("RFC002", reviewers=[reviewer(perspective="lawyer")])

        code, output, errors = store.run("rfc", "check")

        self.assertEqual(0, code, output)
        self.assertIn("2 RFCs read: 0 errors, 0 warnings", output)
        self.assertEqual(1, errors.count("\n"), errors)
        self.assertIn("rfcs/vocabulary.yml is not there; signals and "
                      "perspectives are not compared", errors)

    def test_an_absent_key_compares_none_of_its_words(self):
        store = Store(self, vocabulary=False)
        (store.rfcs / "vocabulary.yml").write_text(
            "signals:\n  users-affected: people notice\n",
            encoding="utf-8")
        store.rfc("RFC001", signals=["shiny"],
                  reviewers=[reviewer(perspective="lawyer")])

        code, output, errors = store.run("rfc", "check")

        self.assertEqual(["signals[1] 'shiny' is not a word in "
                          "rfcs/vocabulary.yml signals"],
                         findings_in(store)[1])
        self.assertIn("declares no perspectives; perspectives are not "
                      "compared", errors)


class OptionCountTest(unittest.TestCase):

    def test_one_and_five_options_warn(self):
        for count in (1, 5):
            with self.subTest(count=count):
                store = Store(self)
                store.rfc("RFC001", options=[option(key)
                                             for key in "ABCDE"[:count]])

                errors, warnings = findings_in(store)

                self.assertEqual([], errors)
                self.assertEqual([f"options holds {count}; the schema "
                                  f"expects 2 to 4"], warnings)

    def test_two_three_and_four_options_do_not(self):
        for count in (2, 3, 4):
            with self.subTest(count=count):
                store = Store(self)
                store.rfc("RFC001", options=[option(key)
                                             for key in "ABCD"[:count]])

                self.assertEqual(([], []), findings_in(store))


class AcceptedTest(unittest.TestCase):

    def test_accepted_without_an_answer_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", state="accepted",
                  reviewers=[human_accept()])

        errors, _ = findings_in(store)

        self.assertEqual(["accepted without an answer"], errors)

    def test_accepted_without_a_required_accept_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", state="accepted", answer=ANSWER,
                  reviewers=[reviewer(verdict="pending"),
                             reviewer("engineering", "agent", "optional",
                                      "reject")])

        errors, _ = findings_in(store)

        self.assertEqual(["accepted while the required reviewer "
                          "maintainer (human) says pending"], errors)

    def test_accepted_with_an_answer_and_every_required_accept_holds(self):
        store = Store(self)
        store.rfc("RFC001", state="accepted", answer=ANSWER,
                  reviewers=[human_accept(),
                             reviewer("engineering", "agent", "optional",
                                      "reject")])

        self.assertEqual(([], []), findings_in(store))


class OptionKeysTest(unittest.TestCase):

    def test_a_recommendation_naming_no_option_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", recommendation="Z")

        errors, _ = findings_in(store)

        self.assertEqual(["recommendation names option 'Z', which this "
                          "RFC does not have"], errors)

    def test_an_answer_naming_no_option_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", answer={**ANSWER, "chosen": "Z"})

        errors, _ = findings_in(store)

        self.assertEqual(["answer.chosen names option 'Z', which this "
                          "RFC does not have"], errors)

    def test_an_option_key_used_twice_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", options=[option("A"), option("A")])

        errors, _ = findings_in(store)

        self.assertEqual(["option key 'A' is used 2 times"], errors)


class TheBoardTest(unittest.TestCase):

    def test_a_task_id_not_on_the_board_is_an_error(self):
        for field in ("blocks", "tasks"):
            with self.subTest(field=field):
                store = Store(self)
                store.rfc("RFC001", **{field: ["F001", "F999"]})

                errors, _ = findings_in(store)

                self.assertEqual([f"{field}[2] names F999, which is not "
                                  f"on the board"], errors)

    def test_a_task_in_any_tier_is_on_the_board(self):
        store = Store(self, tasks=())
        store.task("F007", tier="archive")
        store.rfc("RFC001", tasks=["F007"], blocks=["F007"])

        self.assertEqual(([], []), findings_in(store))

    def test_a_store_without_tasks_answers_every_id_is_missing(self):
        store = Store(self, tasks=())
        store.rfc("RFC001", blocks=["F001"], tasks=[])

        code, output, errors = store.run("rfc", "check")

        self.assertEqual(2, code, errors)
        self.assertIn("blocks[1] names F001, which is not on the board",
                      output)


class TheHeaderTest(unittest.TestCase):

    def test_a_missing_key_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", why=...)

        self.assertEqual(["why is missing"], findings_in(store)[0])

    def test_an_unknown_key_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", owner="someone")

        self.assertEqual(["owner is not a key the schema declares"],
                         findings_in(store)[0])

    def test_a_missing_sub_field_is_an_error(self):
        store = Store(self)
        missing = reviewer()
        del missing["role"]
        store.rfc("RFC001", reviewers=[missing])

        self.assertEqual(["reviewers[1].role is missing"],
                         findings_in(store)[0])

    def test_a_malformed_date_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[reviewer(date="4 October")])

        self.assertEqual(["reviewers[1].date '4 October' is not a date, "
                          "YYYY-MM-DD"], findings_in(store)[0])

    def test_a_list_field_holding_a_word_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", blocks="F001")

        self.assertEqual(["blocks is not a list"], findings_in(store)[0])

    def test_an_id_not_matching_its_directory_is_an_error(self):
        store = Store(self)
        store.rfc("RFC002", slug="moved", id="RFC003")

        self.assertEqual(["id RFC003 does not match its directory "
                          "RFC002-moved"], findings_in(store)[0])

    def test_an_id_two_directories_claim_is_an_error_on_both(self):
        store = Store(self)
        store.rfc("RFC001", slug="one")
        store.rfc("RFC001", slug="two")

        errors, _ = findings_in(store)

        self.assertEqual(2 * ["RFC001 is claimed by 2 directories: "
                              "RFC001-one, RFC001-two"], errors)

    def test_a_comment_with_quotation_marks_loads_unchanged(self):
        store = Store(self)
        store.raw("RFC001-quoted", QUOTED)

        schema = load_rfc_schema(store.root)
        loaded = load_rfcs(store.root, schema).rfcs[0]

        self.assertEqual('She said "no", and then \'maybe\'.\n'
                         'A second line: "kept".',
                         loaded.reviewers[0].comment)
        self.assertEqual(([], []), findings_in(store))


class ReviewRoundOneTest(unittest.TestCase):
    """The rules the first review found missing or unproven."""

    def test_accepted_with_an_answer_of_empty_parts_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", state="accepted",
                  answer={"chosen": None, "rationale": None,
                          "date": None},
                  reviewers=[human_accept()])

        errors, _ = findings_in(store)

        self.assertEqual(["accepted with an empty answer.chosen",
                          "accepted with an empty answer.rationale",
                          "accepted with an empty answer.date"], errors)

    def test_an_id_named_twice_warns_and_is_counted_once(self):
        store = Store(self)
        store.rfc("RFC001", blocks=["F001", "F002", "F001"],
                  related=["P001", "P001"])

        code, output, _ = store.run("rfc", "check")
        _, shown, _ = store.run("rfc", "show", "RFC001")
        _, waiting, _ = store.run("rfc", "waiting")

        self.assertEqual(0, code, output)
        self.assertIn("blocks names F001 2 times", output)
        self.assertIn("related names P001 2 times", output)
        self.assertIn("blocks 2 tasks", shown)
        self.assertIn("RFC001  blocks 2 tasks", waiting)

    def test_a_missing_body_is_an_error(self):
        store = Store(self)
        directory = store.rfc("RFC001")
        (directory / "10-body.md").unlink()

        code, output, _ = store.run("rfc", "check")

        self.assertEqual(2, code)
        self.assertIn("RFC001-a-question/10-body.md: 10-body.md is "
                      "missing; the schema requires it", output)

    def test_a_vocabulary_key_holding_a_list_is_malformed(self):
        store = Store(self, vocabulary=False)
        (store.rfcs / "vocabulary.yml").write_text(
            "signals:\n  users-affected: people notice\n"
            "perspectives:\n  - maintainer\n  - user\n",
            encoding="utf-8")
        store.rfc("RFC001")

        code, output, errors = store.run("rfc", "check")

        self.assertEqual(1, code, output)
        self.assertIn("perspectives is not a mapping of word to what it "
                      "means", errors)
        self.assertNotIn("declares no perspectives", errors)


class UnreadableTest(unittest.TestCase):

    def test_an_unreadable_header_is_a_finding_and_others_are_checked(
            self):
        store = Store(self)
        store.raw("RFC001-broken", "id: [unclosed\n")
        store.rfc("RFC002", state="open")

        code, output, _ = store.run("rfc", "check")

        self.assertEqual(2, code)
        self.assertIn("RFC001-broken/00-meta.yml: cannot be read", output)
        self.assertIn("state 'open' is not one of", output)
        self.assertIn("2 RFCs read: 2 errors", output)

    def test_a_store_whose_schema_has_no_rfc_section_cannot_check(self):
        store = Store(self)
        schema = store.root / "schema.yml"
        text = schema.read_text(encoding="utf-8")
        schema.write_text(text.replace("\nrfc:\n", "\nnot_rfc:\n"),
                          encoding="utf-8")

        code, output, errors = store.run("rfc", "check")

        self.assertEqual(1, code)
        self.assertEqual("", output)
        self.assertIn("schema.yml declares no rfc.", errors)


QUOTED = """\
id: RFC001
title: "Quoted"
why: A comment in a reviewer's own words.
signals: []
state: proposed
tasks: []
blocks: []
related: []
options:
  - key: A
    summary: One
    gains: Some.
    costs: Some.
  - key: B
    summary: Two
    gains: Some.
    costs: Some.
recommendation: A
reviewers:
  - perspective: maintainer
    kind: human
    role: required
    verdict: questions
    date: 2026-10-04
    comment: |
      She said "no", and then 'maybe'.
      A second line: "kept".
    recorded_by: maintainer
answer:
becomes_artifact: []
"""


if __name__ == "__main__":
    unittest.main()
