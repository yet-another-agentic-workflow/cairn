"""Where a perspective's file is, and the files the fixture ships.

``rfc perspective`` is how the review skill finds the file it reads
without naming a path. The fixture's four files are the examples a
project copies, so their shape is tested here too, with the words the
vocabulary compares a reviewer's perspective against.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rfc_store import (  # noqa: E402
    PROJECT,
    VOCABULARY,
    Store,
    reviewer,
    run_in,
)

PERSPECTIVES = PROJECT / "doc" / "perspectives"

SIGNALS = {"users-affected", "hard-to-undo", "wide-scope", "rule-broken",
           "direction"}
POINTS_OF_VIEW = {"maintainer", "user", "engineering", "cost", "vision"}


class WhereTheFileIsTest(unittest.TestCase):

    def test_a_name_with_a_file_prints_its_absolute_path(self):
        code, output, errors = run_in(PROJECT, "rfc", "perspective",
                                      "engineering")

        self.assertEqual(0, code, errors)
        self.assertEqual(f"{PERSPECTIVES / 'engineering.md'}\n", output)

    def test_the_same_path_is_printed_from_a_subdirectory(self):
        code, output, _ = run_in(PROJECT / "doc" / "roadmap" / "rfcs",
                                 "rfc", "perspective", "user")

        self.assertEqual(0, code)
        self.assertEqual(f"{PERSPECTIVES / 'user.md'}\n", output)

    def test_a_name_without_a_file_names_the_files_there_are(self):
        before = sorted(PERSPECTIVES.iterdir())

        code, output, errors = run_in(PROJECT, "rfc", "perspective",
                                      "maintainer")

        self.assertNotEqual(0, code)
        self.assertEqual("", output)
        self.assertIn("doc/perspectives/maintainer.md is not there", errors)
        self.assertIn("holds cost, engineering, user, vision", errors)
        self.assertEqual(before, sorted(PERSPECTIVES.iterdir()))

    def test_a_name_that_is_a_path_is_refused(self):
        code, _, errors = run_in(PROJECT, "rfc", "perspective",
                                 "../roadmap/schema")

        self.assertNotEqual(0, code)
        self.assertIn("is not a perspective name", errors)

    def test_in_a_store_with_no_repository_above_it_refuses(self):
        store = Store(self)

        code, output, errors = store.run("rfc", "perspective", "user")

        self.assertNotEqual(0, code)
        self.assertEqual("", output)
        self.assertIn("the working directory is in none", errors)


class TheFixtureFilesTest(unittest.TestCase):
    """Each file: a title, what it cares about, 3 to 5 questions."""

    def test_the_fixture_ships_four_perspectives(self):
        self.assertEqual(["cost.md", "engineering.md", "user.md",
                          "vision.md"],
                         sorted(path.name for path in
                                PERSPECTIVES.iterdir()))

    def test_each_has_the_three_parts(self):
        for path in sorted(PERSPECTIVES.iterdir()):
            with self.subTest(file=path.name):
                text = path.read_text(encoding="utf-8")
                cares, questions = sections(text)

                self.assertTrue(text.startswith(f"# {path.stem}\n"))
                self.assertGreaterEqual(len(cares), 2)
                self.assertLessEqual(len(cares), 4)
                numbered = [line for line in questions
                            if re.match(r"^[0-9]+\. ", line)]
                self.assertGreaterEqual(len(numbered), 3)
                self.assertLessEqual(len(numbered), 5)


def sections(text: str) -> tuple[list[str], list[str]]:
    """The non-empty lines under "Cares about" and under "Questions"."""
    cares = text.split("## Cares about\n")[1].split("## Questions\n")[0]
    questions = text.split("## Questions\n")[1]
    return ([line for line in cares.splitlines() if line.strip()],
            [line for line in questions.splitlines() if line.strip()])


class TheVocabularyTest(unittest.TestCase):

    def test_the_fixture_vocabulary_holds_the_ten_words(self):
        words = yaml.safe_load(VOCABULARY.read_text(encoding="utf-8"))

        self.assertEqual(SIGNALS, set(words["signals"]))
        self.assertEqual(POINTS_OF_VIEW, set(words["perspectives"]))

    def test_none_of_the_ten_words_is_a_warning(self):
        store = Store(self)
        store.rfc("RFC001", signals=sorted(SIGNALS), reviewers=[
            reviewer(name, "agent", "optional")
            for name in sorted(POINTS_OF_VIEW)])

        code, output, errors = store.run("rfc", "check")

        self.assertEqual(0, code, errors)
        self.assertEqual("1 RFC read: 0 errors, 0 warnings\n", output)
        self.assertEqual("", errors)

    def test_a_word_outside_them_still_warns(self):
        store = Store(self)
        store.rfc("RFC001", signals=["urgent"],
                  reviewers=[reviewer("security", "agent", "optional")])

        _, output, _ = store.run("rfc", "check")

        self.assertIn("signals[1] 'urgent' is not a word", output)
        self.assertIn("perspective 'security' is not a word", output)


if __name__ == "__main__":
    unittest.main()
