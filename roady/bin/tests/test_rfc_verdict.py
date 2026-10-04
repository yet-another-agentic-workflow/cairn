"""A verdict in a human's name: ``recorded_by``, ``rfc verdict``,
``rfc signed``, and what ``rfc show`` says of it.

Nothing proves a person wrote a row. What is tested is the trace: a
human's verdict without the name of whoever wrote it down is an error,
the one writer for a human's row refuses an agent's and says in its
commit in whose name it wrote and by whom, and one list shows every
verdict standing in a human's name.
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

ROWS = [reviewer(), reviewer("user", "agent", "optional")]

# The words a careless writer breaks: quotes, a colon, a hash, lines.
WORDS = ('Fine: "thirty" days it is.\n'
         "# not a comment, a line of mine\n"
         "And 'that' is all.")


def files(store: Store, name: str = NAME) -> tuple[str, str]:
    directory = store.rfcs / name
    return ((directory / "00-meta.yml").read_text(encoding="utf-8"),
            (directory / "10-body.md").read_text(encoding="utf-8"))


def rows(store: Store, name: str = NAME) -> list:
    return yaml.safe_load(files(store, name)[0])["reviewers"]


def verdict(store: Store, perspective: str = "maintainer",
            given: str = "accept", comment: str = "As recommended.",
            recorded_by: str = "lead") -> tuple[int, str, str]:
    return store.run("rfc", "verdict", "RFC001", "--perspective",
                     perspective, "--verdict", given, "--comment",
                     comment, "--recorded-by", recorded_by)


def store_with(test: unittest.TestCase, **changed) -> Store:
    store = Store(test, git=True)
    store.rfc("RFC001", **{"reviewers": ROWS, **changed})
    store.commit("one RFC")
    return store


class RecordedByIsCheckedTest(unittest.TestCase):

    def check(self, store: Store) -> str:
        return store.run("rfc", "check")[1]

    def test_a_human_verdict_without_it_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[reviewer(verdict="questions")])

        output = self.check(store)

        self.assertIn("reviewers[1] is a human's questions with no "
                      "recorded_by; say who wrote it", output)
        self.assertIn("1 error", output)

    def test_a_pending_human_row_does_not_need_it(self):
        store = Store(self)
        store.rfc("RFC001")

        self.assertIn("0 errors", self.check(store))

    def test_an_agent_verdict_does_not_need_it(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[
            reviewer(), reviewer("user", "agent", "optional", "reject")])

        self.assertIn("0 errors", self.check(store))

    def test_a_human_verdict_with_it_holds(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[
            reviewer(verdict="reject", recorded_by="maintainer")])

        self.assertIn("0 errors", self.check(store))

    def test_a_store_whose_schema_has_no_such_key_is_not_asked(self):
        store = Store(self)
        schema = store.root / "schema.yml"
        text = schema.read_text(encoding="utf-8")
        start = text.index("      recorded_by:\n")
        end = text.index("  answer:\n", start)
        schema.write_text(text[:start] + text[end:], encoding="utf-8")
        store.rfc("RFC001", reviewers=[reviewer(verdict="questions")])

        self.assertIn("0 errors", self.check(store))


class TheWriterTest(unittest.TestCase):

    def test_it_fills_the_humans_row_and_says_who_recorded_it(self):
        store = store_with(self)
        before = date.today()

        code, output, errors = verdict(store, comment=WORDS)

        after = date.today()
        self.assertEqual(0, code, errors)
        human = rows(store)[0]
        self.assertEqual("accept", human["verdict"])
        self.assertEqual("lead", human["recorded_by"])
        self.assertIn(human["date"], (before, after))
        self.assertIn("RFC001: maintainer (human) pending -> accept, "
                      "recorded by lead", output)

    def test_the_words_read_back_unchanged(self):
        store = store_with(self)

        verdict(store, comment=WORDS)

        self.assertEqual(WORDS, rows(store)[0]["comment"].rstrip("\n"))
        _, shown, _ = store.run("rfc", "show", "RFC001")
        self.assertIn("# not a comment, a line of mine", shown)

    def test_the_agents_row_is_left_as_it_was(self):
        store = store_with(self)

        verdict(store)

        self.assertEqual(ROWS[1], rows(store)[1])

    def test_a_human_who_asked_questions_answers_again(self):
        store = store_with(self, reviewers=[
            reviewer(verdict="questions", recorded_by="maintainer",
                     comment="Why thirty?")])

        code, output, errors = verdict(store, recorded_by="maintainer")

        self.assertEqual(0, code, errors)
        self.assertIn("questions -> accept", output)
        self.assertEqual("accept", rows(store)[0]["verdict"])

    def test_the_commit_says_in_whose_name_and_by_whom(self):
        store = store_with(self)

        verdict(store)

        self.assertEqual("chore(roadmap): record maintainer verdict on "
                         "RFC001 in a human's name, by lead",
                         store.git("log", "-1", "--format=%s"))

    def test_it_commits_that_rfcs_directory_and_nothing_else(self):
        store = Store(self, git=True)
        store.rfc("RFC001", reviewers=ROWS)
        store.rfc("RFC002", slug="another", reviewers=ROWS)
        store.commit("two RFCs")
        other = store.rfcs / "RFC002-another"
        (other / "10-body.md").write_text("# Staged\n", encoding="utf-8")
        store.git("add", str(other / "10-body.md"))
        (other / "00-meta.yml").write_text("id: RFC002\n",
                                           encoding="utf-8")

        code, output, errors = verdict(store)

        self.assertEqual(0, code, errors)
        self.assertEqual(f"rfcs/{NAME}/00-meta.yml",
                         store.git("show", "--name-only", "--format=",
                                   "HEAD"))
        self.assertEqual("rfcs/RFC002-another/10-body.md",
                         store.git("diff", "--cached", "--name-only"))
        self.assertEqual("rfcs/RFC002-another/00-meta.yml",
                         store.git("diff", "--name-only"))
        self.assertIn("  carried 00-meta.yml\n", output)


class TheWriterRefusesTest(unittest.TestCase):
    """Every refusal: exit 2, both files and the history as they were."""

    def assertRefused(self, store: Store, said: str, **named) -> None:
        before = files(store)
        head = store.git("rev-parse", "HEAD")

        code, output, errors = verdict(store, **named)

        self.assertEqual(2, code, errors)
        self.assertEqual("", output)
        self.assertIn(said, errors)
        self.assertEqual(before, files(store))
        self.assertEqual(head, store.git("rev-parse", "HEAD"))

    def test_an_agents_row_is_refused(self):
        self.assertRefused(store_with(self), perspective="user",
                           said="RFC001's user row is an agent's; rfc "
                                "verdict writes a human's row only")

    def test_a_perspective_with_no_row_is_refused(self):
        self.assertRefused(store_with(self), perspective="cost",
                           said="RFC001 has no cost row")

    def test_two_human_rows_of_one_perspective_are_refused(self):
        store = store_with(self, reviewers=[reviewer(),
                                            reviewer(role="optional")])

        self.assertRefused(store, said="2 human rows for maintainer")

    def test_no_one_named_as_recording_it_is_refused(self):
        self.assertRefused(store_with(self), recorded_by=" ",
                           said="says who recorded it")

    def test_pending_is_refused(self):
        self.assertRefused(store_with(self), given="pending",
                           said="'pending' is not a verdict")

    def test_an_rfc_already_accepted_is_refused(self):
        store = store_with(self, state="accepted", answer=ANSWER,
                           reviewers=[reviewer(verdict="accept",
                                               recorded_by="lead")])

        self.assertRefused(store, said="RFC001 is accepted")

    def test_rfc_review_still_refuses_the_humans_row(self):
        store = store_with(self)
        before = files(store)

        code, _, errors = store.run(
            "rfc", "review", "RFC001", "--perspective", "maintainer",
            "--verdict", "accept", "--comment", "Fine.")

        self.assertEqual(2, code)
        self.assertIn("is a human's", errors)
        self.assertEqual(before, files(store))


class ShowSaysWhoRecordedItTest(unittest.TestCase):

    def test_a_human_verdict_names_who_recorded_it(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[
            reviewer(verdict="accept", date="2026-10-04",
                     recorded_by="lead")])

        _, output, _ = store.run("rfc", "show", "RFC001")

        self.assertIn("maintainer (human)  required  accept 2026-10-04, "
                      "recorded by lead", output)

    def test_an_agents_row_names_nobody(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[reviewer(
            "user", "agent", "optional", "accept", date="2026-10-04",
            recorded_by="lead")])

        _, output, _ = store.run("rfc", "show", "RFC001")

        self.assertNotIn("recorded by", output)


class SignedTest(unittest.TestCase):

    def test_every_human_verdict_newest_first(self):
        store = Store(self)
        store.rfc("RFC001", title="Older", reviewers=[
            reviewer(verdict="questions", date="2026-10-01",
                     recorded_by="maintainer")])
        store.rfc("RFC002", slug="accepted", title="Accepted",
                  state="accepted", answer={**ANSWER, "chosen": "B"},
                  recommendation="B", reviewers=[
                      reviewer(verdict="accept", date="2026-10-03",
                               recorded_by="lead"),
                      reviewer("cost", verdict="reject",
                               date="2026-10-02", recorded_by="lead",
                               role="optional")])
        store.rfc("RFC003", slug="not-listed", reviewers=[
            reviewer(),
            reviewer("user", "agent", "optional", "reject",
                     date="2026-10-04")])

        code, output, errors = store.run("rfc", "signed")

        self.assertEqual(0, code, errors)
        self.assertEqual(
            "2026-10-03  RFC002  Accepted  maintainer  accept     "
            "chose B  recorded by lead\n"
            "2026-10-02  RFC002  Accepted  cost        reject              "
            "recorded by lead\n"
            "2026-10-01  RFC001  Older     maintainer  questions           "
            "recorded by maintainer\n", output)

    def test_none_is_one_line_and_nothing_is_written(self):
        store = Store(self, git=True)
        store.rfc("RFC001")
        store.commit("one RFC")

        code, output, _ = store.run("rfc", "signed")

        self.assertEqual(0, code)
        self.assertEqual("no verdict is recorded in a human's name\n",
                         output)
        self.assertEqual("", store.git("status", "--porcelain"))


if __name__ == "__main__":
    unittest.main()
