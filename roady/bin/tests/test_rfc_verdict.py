"""A verdict in a human's name: ``recorded_by``, ``option``,
``history``, ``rfc verdict``, ``rfc signed``, and what ``rfc show``
says of it.

Nothing proves a person wrote a row. What is tested is the trace: a
human's verdict without the name of whoever wrote it down is an error;
a human's accept names the option it accepts, and an answer choosing
another is refused; a re-answer keeps the earlier verdict; the one
writer for a human's row refuses an agent's and says in its commit in
whose name it wrote and by whom; and one list shows every verdict ever
recorded in a human's name.
"""

from __future__ import annotations

import io
import re
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rfc_store import ANSWER, Store, reviewer  # noqa: E402
from roady_lib.cli import main  # noqa: E402
from roady_lib.rfc.cli import KEPT  # noqa: E402

NAME = "RFC001-a-question"
ROADY = Path(__file__).resolve().parents[2]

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
            recorded_by: str = "lead",
            option: str | None = "A") -> tuple[int, str, str]:
    argv = ["rfc", "verdict", "RFC001", "--perspective", perspective,
            "--verdict", given, "--comment", comment, "--recorded-by",
            recorded_by]
    if option is not None:
        argv += ["--option", option]
    return store.run(*argv)


def store_with(test: unittest.TestCase, **changed) -> Store:
    store = Store(test, git=True)
    store.rfc("RFC001", **{"reviewers": ROWS, **changed})
    store.commit("one RFC")
    return store


def without_reviewer_keys(store: Store, *keys: str) -> None:
    """The store's schema as it was before these reviewer keys."""
    schema = store.root / "schema.yml"
    text = schema.read_text(encoding="utf-8")
    for key in keys:
        start = text.index(f"      {key}:\n", text.index("  reviewer:\n"))
        end = re.compile(r"^      \S|^  \S", re.M).search(text, start + 1)
        text = text[:start] + text[end.start():]
    schema.write_text(text, encoding="utf-8")


class RecordedByIsCheckedTest(unittest.TestCase):

    def check(self, store: Store) -> tuple[str, str]:
        _, output, errors = store.run("rfc", "check")
        return output, errors

    def test_a_human_verdict_without_it_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[reviewer(verdict="questions")])

        output, _ = self.check(store)

        self.assertIn("reviewers[1] is a human's questions with no "
                      "recorded_by; say who wrote it", output)
        self.assertIn("1 error", output)

    def test_an_earlier_human_verdict_without_it_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[reviewer(
            verdict="questions", recorded_by="lead",
            history=[{"verdict": "reject"}])])

        output, _ = self.check(store)

        self.assertIn("reviewers[1].history[1] is a human's reject with "
                      "no recorded_by", output)

    def test_a_pending_human_row_does_not_need_it(self):
        store = Store(self)
        store.rfc("RFC001")

        self.assertIn("0 errors", self.check(store)[0])

    def test_an_agent_verdict_does_not_need_it(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[
            reviewer(), reviewer("user", "agent", "optional", "reject")])

        self.assertIn("0 errors", self.check(store)[0])

    def test_a_human_verdict_with_it_holds(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[
            reviewer(verdict="reject", recorded_by="maintainer")])

        output, errors = self.check(store)

        self.assertIn("0 errors", output)
        self.assertEqual("", errors)

    def test_a_schema_without_the_key_is_not_asked_and_says_so(self):
        store = Store(self)
        without_reviewer_keys(store, "recorded_by")
        store.rfc("RFC001", reviewers=[reviewer(verdict="questions")])

        output, errors = self.check(store)
        _, _, signed_errors = store.run("rfc", "signed")

        self.assertIn("0 errors", output)
        note = ("note: schema.yml's rfc reviewer declares no recorded_by; "
                "who recorded a human's verdict is not checked\n")
        self.assertEqual(note, errors)
        self.assertEqual(note, signed_errors)

    def test_rfc_verdict_still_refuses_in_such_a_store(self):
        store = store_with(self)
        without_reviewer_keys(store, "recorded_by")
        store.commit("an older schema")
        before = files(store)

        code, output, errors = verdict(store)

        self.assertEqual(2, code)
        self.assertEqual("", output)
        self.assertIn("recorded_by is not a key the schema declares",
                      errors)
        self.assertEqual(before, files(store))


class AnAcceptNamesItsOptionTest(unittest.TestCase):

    def accepted(self, chosen: str, accepted: str) -> Store:
        store = Store(self, git=True)
        store.rfc("RFC001", state="proposed",
                  answer={**ANSWER, "chosen": chosen},
                  reviewers=[reviewer(verdict="accept", option=accepted,
                                      recorded_by="lead")])
        store.commit("one RFC")
        return store

    def test_an_answer_choosing_another_option_refuses_accepting(self):
        store = self.accepted(chosen="B", accepted="A")
        head = store.git("rev-parse", "HEAD")

        code, _, errors = store.run("rfc", "state", "RFC001", "accepted")

        self.assertEqual(2, code)
        self.assertIn("answer.chosen is B, but the required reviewer "
                      "maintainer (human) accepted A", errors)
        self.assertEqual(head, store.git("rev-parse", "HEAD"))

    def test_the_option_the_human_accepted_is_accepted(self):
        store = self.accepted(chosen="A", accepted="A")

        code, _, errors = store.run("rfc", "state", "RFC001", "accepted")

        self.assertEqual(0, code, errors)

    def test_a_required_human_accept_naming_no_option_refuses(self):
        store = self.accepted(chosen="A", accepted=None)

        code, _, errors = store.run("rfc", "state", "RFC001", "accepted")

        self.assertEqual(2, code)
        self.assertIn("maintainer (human) named no option", errors)

    def test_an_option_the_rfc_does_not_have_is_an_error(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[reviewer(
            verdict="accept", option="Z", recorded_by="lead")])

        _, output, _ = store.run("rfc", "check")

        self.assertIn("reviewers[1].option names option 'Z'", output)

    def test_show_and_signed_print_the_humans_option_not_the_answer(self):
        store = Store(self)
        store.rfc("RFC001", state="proposed",
                  answer={**ANSWER, "chosen": "B"},
                  reviewers=[reviewer(verdict="accept", option="A",
                                      date="2026-10-04",
                                      recorded_by="lead")])

        _, shown, _ = store.run("rfc", "show", "RFC001")
        _, listed, _ = store.run("rfc", "signed")

        self.assertIn("maintainer (human)  required  accept A 2026-10-04",
                      shown)
        self.assertIn("maintainer  accept A  recorded by lead", listed)
        self.assertNotIn("accept B", shown + listed)


class TheWriterTest(unittest.TestCase):

    def test_it_fills_the_humans_row_and_says_who_recorded_it(self):
        store = store_with(self)
        before = date.today()

        code, output, errors = verdict(store, comment=WORDS)

        after = date.today()
        self.assertEqual(0, code, errors)
        human = rows(store)[0]
        self.assertEqual("accept", human["verdict"])
        self.assertEqual("A", human["option"])
        self.assertEqual("lead", human["recorded_by"])
        self.assertIn(human["date"], (before, after))
        self.assertNotIn("history", human)
        self.assertIn("RFC001: maintainer (human) pending -> accept A, "
                      'recorded by "lead"', output)

    def test_questions_and_reject_name_no_option(self):
        store = store_with(self)

        code, _, errors = verdict(store, given="questions", option=None)

        self.assertEqual(0, code, errors)
        self.assertNotIn("option", rows(store)[0])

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


# The maintainer asked questions; the lead recorded them.
ASKED = reviewer(verdict="questions", date="2026-10-01",
                 recorded_by="maintainer", comment="Why thirty?\n")


class AReAnswerKeepsTheEarlierOneTest(unittest.TestCase):

    def test_the_earlier_verdict_moves_into_the_history(self):
        store = store_with(self, reviewers=[ASKED])

        code, output, errors = verdict(store)

        self.assertEqual(0, code, errors)
        human = rows(store)[0]
        self.assertEqual(("accept", "A", "lead"),
                         (human["verdict"], human["option"],
                          human["recorded_by"]))
        self.assertEqual([{"verdict": "questions",
                           "date": "2026-10-01",
                           "comment": "Why thirty?\n",
                           "recorded_by": "maintainer"}],
                         human["history"])
        self.assertIn("questions -> accept A", output)
        self.assertIn("questions 2026-10-01 is kept in the row's history",
                      output)

    def test_a_third_answer_appends_oldest_first(self):
        store = store_with(self, reviewers=[ASKED])
        verdict(store)

        code, _, errors = verdict(store, given="reject", option=None,
                                  recorded_by="maintainer")

        self.assertEqual(0, code, errors)
        history = rows(store)[0]["history"]
        self.assertEqual(["questions", "accept"],
                         [entry["verdict"] for entry in history])
        self.assertEqual("A", history[1]["option"])

    def test_rfc_check_reads_the_history_and_finds_nothing(self):
        store = store_with(self, reviewers=[ASKED])
        code, _, errors = verdict(store)
        self.assertEqual(0, code, errors)
        self.assertIn("history", rows(store)[0])

        _, output, _ = store.run("rfc", "check")

        self.assertEqual("1 RFC read: 0 errors, 0 warnings\n", output)

    def test_rfc_check_reads_each_history_entry_against_the_schema(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[reviewer(
            verdict="questions", recorded_by="lead",
            history=[{"verdict": "maybe", "option": "Z",
                      "recorded_by": "lead"}])])

        _, output, _ = store.run("rfc", "check")

        self.assertIn("reviewers[1].history[1].verdict 'maybe' is not one "
                      "of questions, accept, reject", output)
        self.assertIn("reviewers[1].history[1].option names option 'Z'",
                      output)

    def test_show_prints_the_current_one_and_counts_the_earlier(self):
        store = store_with(self, reviewers=[ASKED])
        verdict(store)

        _, shown, _ = store.run("rfc", "show", "RFC001")

        self.assertIn('accept A', shown)
        self.assertIn("1 earlier verdict; roady rfc signed lists every "
                      "one", shown)
        self.assertNotIn("Why thirty?", shown)

    def test_signed_lists_every_one_and_marks_the_earlier(self):
        store = store_with(self, reviewers=[ASKED])
        verdict(store)

        _, listed, _ = store.run("rfc", "signed")

        today = date.today().isoformat()
        self.assertEqual(
            f"{today}  RFC001  Keep deleted notes  maintainer  accept A"
            f"            recorded by lead\n"
            f"2026-10-01  RFC001  Keep deleted notes  maintainer  "
            f"questions  earlier  recorded by maintainer\n", listed)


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

    def test_an_accept_naming_no_option_is_refused(self):
        self.assertRefused(store_with(self), option=None,
                           said="a human's accept names the option it "
                                "accepts")

    def test_an_option_on_questions_is_refused(self):
        self.assertRefused(store_with(self), given="questions",
                           said="only an accept names an option")

    def test_an_option_the_rfc_does_not_have_is_refused(self):
        self.assertRefused(store_with(self), option="Z",
                           said="RFC001 has no option 'Z'")

    def test_pending_is_refused(self):
        self.assertRefused(store_with(self), given="pending", option=None,
                           said="'pending' is not a verdict")

    def test_an_rfc_already_accepted_is_refused(self):
        store = store_with(self, state="accepted", answer=ANSWER,
                           reviewers=[reviewer(verdict="accept",
                                               option="A",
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

    def test_a_human_verdict_names_who_recorded_it_quoted(self):
        store = Store(self)
        store.rfc("RFC001", reviewers=[
            reviewer(verdict="accept", option="A", date="2026-10-04",
                     recorded_by="lead, for the maintainer",
                     comment="Fine."),
            reviewer("user", "agent", "optional", "accept",
                     date="2026-10-04")])

        _, output, _ = store.run("rfc", "show", "RFC001")

        self.assertIn(
            "  maintainer (human)  required  accept A 2026-10-04  "
            'recorded by "lead, for the maintainer"\n'
            "                                                     Fine.\n"
            "  user (agent)        optional  accept 2026-10-04\n", output)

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
                      reviewer(verdict="accept", option="B",
                               date="2026-10-03", recorded_by="lead"),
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
            "2026-10-03  RFC002  Accepted  maintainer  accept B   "
            "recorded by lead\n"
            "2026-10-02  RFC002  Accepted  cost        reject     "
            "recorded by lead\n"
            "2026-10-01  RFC001  Older     maintainer  questions  "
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


class OneSentenceEverywhereTest(unittest.TestCase):
    """That a re-answer keeps the earlier verdict is said in the same
    words in the help and on every page that describes a verdict."""

    def test_help_reference_toolbox_and_readme_say_it(self):
        texts = {"rfc verdict --help": help_text("verdict"),
                 "rfc signed --help": help_text("signed")}
        for page in ("doc/reference/rfc.md", "doc/toolbox.md",
                     "README.md"):
            texts[page] = (ROADY / page).read_text(encoding="utf-8")
        for where, text in texts.items():
            with self.subTest(where=where):
                self.assertIn(KEPT, " ".join(text.split()))


def help_text(command: str) -> str:
    """What ``--help`` prints; argparse ends it by exiting."""
    output = io.StringIO()
    try:
        with redirect_stdout(output):
            main(["rfc", command, "--help"])
    except SystemExit:
        pass
    return output.getvalue()


if __name__ == "__main__":
    unittest.main()
