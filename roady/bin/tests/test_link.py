"""Tests for the pointer that lets a command run from inside the store.

The file itself — what it holds and what it refuses — and the command
that writes it, driven at the real entry point from a directory of the
test's own. No test writes a pointer into this repository or into either
fixture project: the file is machine-local, and one that got committed
would name a checkout nobody else has.
"""

from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib import link  # noqa: E402
from roady_lib.cli import main  # noqa: E402
from roady_lib.errors import ConfigurationError  # noqa: E402


class LinkTestCase(unittest.TestCase):
    """A checkout and a store beside it, thrown away after each test."""

    def setUp(self):
        parent = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, parent, ignore_errors=True)
        self.parent = parent.resolve()
        self.repository = self.parent / "checkout"
        self.store = self.parent / "board"
        self.store.mkdir()
        self.declare("store: ../board\n")

    def declare(self, text: str) -> None:
        inside = self.repository / ".cairn"
        inside.mkdir(parents=True, exist_ok=True)
        (inside / "roady.yml").write_text(text, encoding="utf-8")

    def pointer_text(self, text: str) -> Path:
        inside = self.store / ".cairn"
        inside.mkdir(parents=True, exist_ok=True)
        path = inside / link.POINTER_FILE
        path.write_text(text, encoding="utf-8")
        return path

    def run_in(self, where: Path, *argv) -> tuple[int, str, str]:
        """The real entry point, run from a directory of the test's own."""
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(where)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()


class PointerFileTest(LinkTestCase):
    """What the file holds, and what it will not hold."""

    def test_what_was_written_is_what_is_read_back(self):
        link.write(self.store, self.repository)

        self.assertEqual(self.repository, link.read(self.store))

    def test_a_directory_with_no_pointer_names_no_repository(self):
        self.assertIsNone(link.read(self.store))

    def test_writing_creates_the_directory_the_file_lives_in(self):
        written = link.write(self.store, self.repository)

        self.assertTrue(written.is_file())
        self.assertEqual(link.pointer(self.store), written)

    def test_writing_again_replaces_the_earlier_answer(self):
        link.write(self.store, self.parent / "first")
        link.write(self.store, self.repository)

        self.assertEqual(self.repository, link.read(self.store))

    def test_a_relative_path_is_refused_by_name(self):
        """The file is read from whatever directory a command was run
        in, so a relative path would name a different place each time."""
        self.pointer_text("repository: ../checkout\n")

        with self.assertRaises(ConfigurationError) as raised:
            link.read(self.store)

        self.assertIn("absolute", str(raised.exception))

    def test_an_unknown_key_is_refused_by_name(self):
        self.pointer_text("checkout: /somewhere\n")

        with self.assertRaises(ConfigurationError) as raised:
            link.read(self.store)

        self.assertIn("checkout", str(raised.exception))

    def test_a_file_that_will_not_parse_is_refused(self):
        self.pointer_text("repository: [unclosed\n")

        with self.assertRaises(ConfigurationError) as raised:
            link.read(self.store)

        self.assertIn(str(link.pointer(self.store)),
                      str(raised.exception))

    def test_a_repository_that_is_not_a_path_is_refused_by_name(self):
        self.pointer_text("repository: 12\n")

        with self.assertRaises(ConfigurationError) as raised:
            link.read(self.store)

        self.assertIn(link.POINTER_KEY, str(raised.exception))


class IgnoringTest(LinkTestCase):
    """The pointer is never committed, and the store is what says so."""

    def test_the_line_is_added_to_a_store_that_ignores_nothing(self):
        self.assertTrue(link.ensure_ignored(self.store))

        self.assertIn(link.IGNORE_LINE,
                      (self.store / link.IGNORE_FILE).read_text())

    def test_an_existing_ignore_file_keeps_what_it_had(self):
        (self.store / link.IGNORE_FILE).write_text("gen/\n",
                                                   encoding="utf-8")

        link.ensure_ignored(self.store)

        lines = (self.store / link.IGNORE_FILE).read_text().split()
        self.assertEqual(["gen/", link.IGNORE_LINE], lines)

    def test_a_store_that_already_ignores_it_is_left_alone(self):
        link.ensure_ignored(self.store)

        self.assertFalse(link.ensure_ignored(self.store))

    def test_a_file_without_a_final_newline_does_not_swallow_the_line(self):
        (self.store / link.IGNORE_FILE).write_text("gen/",
                                                   encoding="utf-8")

        link.ensure_ignored(self.store)

        lines = (self.store / link.IGNORE_FILE).read_text().split()
        self.assertEqual(["gen/", link.IGNORE_LINE], lines)


class LinkCommandTest(LinkTestCase):
    """``roadmap store --link``, run from the checkout."""

    def test_it_writes_the_pointer_for_the_repository_it_was_run_in(self):
        code, output, _ = self.run_in(self.repository, "roadmap",
                                      "store", "--link")

        self.assertEqual(0, code, output)
        self.assertEqual(self.repository, link.read(self.store))

    def test_it_names_the_file_and_the_repository_it_now_holds(self):
        _, output, _ = self.run_in(self.repository, "roadmap", "store",
                                   "--link")

        self.assertIn(str(link.pointer(self.store)), output)
        self.assertIn(str(self.repository), output)

    def test_it_makes_the_store_ignore_the_pointer(self):
        self.run_in(self.repository, "roadmap", "store", "--link")

        self.assertIn(link.IGNORE_LINE,
                      (self.store / link.IGNORE_FILE).read_text())

    def test_running_it_again_says_the_answer_was_already_there(self):
        self.run_in(self.repository, "roadmap", "store", "--link")

        code, output, _ = self.run_in(self.repository, "roadmap",
                                      "store", "--link")

        self.assertEqual(0, code, output)
        self.assertIn("already", output)

    def test_it_repairs_a_pointer_that_names_somewhere_else(self):
        link.write(self.store, self.parent / "moved-away")

        self.run_in(self.repository, "roadmap", "store", "--link")

        self.assertEqual(self.repository, link.read(self.store))

    def test_a_command_from_the_store_then_answers_as_it_does_here(self):
        self.run_in(self.repository, "roadmap", "store", "--link")

        _, from_checkout, _ = self.run_in(self.repository, "roadmap",
                                          "store")
        _, from_store, _ = self.run_in(self.store, "roadmap", "store")

        self.assertEqual(from_checkout, from_store)

    def test_it_writes_nothing_without_the_flag(self):
        self.run_in(self.repository, "roadmap", "store")

        self.assertIsNone(link.read(self.store))


class RefusalTest(LinkTestCase):
    """Where no pointer is written, and what is said instead."""

    def test_a_store_inside_its_repository_is_refused(self):
        self.declare("store: doc/roadmap\n")
        nested = self.repository / "doc" / "roadmap"
        nested.mkdir(parents=True)

        code, _, errors = self.run_in(self.repository, "roadmap",
                                      "store", "--link")

        self.assertEqual(1, code)
        self.assertIsNone(link.read(nested))

    def test_the_refusal_names_the_marker_that_already_answers(self):
        self.declare("store: doc/roadmap\n")
        (self.repository / "doc" / "roadmap").mkdir(parents=True)

        _, _, errors = self.run_in(self.repository, "roadmap", "store",
                                   "--link")

        self.assertIn("roady.yml", errors)
        self.assertIn(str(self.repository), errors)

    def test_a_store_the_repository_does_not_name_is_refused(self):
        """A pointer written knowing the two disagree is one that fails
        the next time it is read."""
        elsewhere = self.parent / "other-board"
        elsewhere.mkdir()

        code, _, errors = self.run_in(self.repository, "roadmap",
                                      "store", "--link", "--roadmap",
                                      str(elsewhere))

        self.assertEqual(1, code)
        self.assertIsNone(link.read(elsewhere))
        self.assertIn(str(self.store), errors)


class FallbackTest(LinkTestCase):
    """``--roadmap`` stands in for a missing configuration, and only
    for that."""

    def test_a_directory_with_no_marker_at_all_still_answers(self):
        """cairn's route in: it names a store on the command line, in a
        repository that has a ``cairn.yml`` and no ``roady.yml``."""
        nowhere = self.parent / "no-tool-here"
        nowhere.mkdir()

        code, output, errors = self.run_in(
            nowhere, "roadmap", "store", "--roadmap", str(self.store))

        self.assertEqual(0, code, errors)
        self.assertEqual(str(self.store), output.strip())

    def test_a_stale_pointer_is_not_covered_up_by_the_flag(self):
        """The pointer has an answer and it is wrong. Falling back
        would hand out a guessed repository while the file that needs
        repairing went unmentioned."""
        link.write(self.store, self.parent / "moved-away")

        code, _, errors = self.run_in(
            self.store, "roadmap", "store", "--roadmap", str(self.store))

        self.assertEqual(1, code)
        self.assertIn(str(link.pointer(self.store)), errors)
        self.assertIn("--link", errors)


if __name__ == "__main__":
    unittest.main()
