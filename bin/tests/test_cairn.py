"""Tests for the entry point itself, rather than for any one group.

What a group answers is covered beside that group. What is covered here
is the tree the groups hang in: that ``--help`` names them, that asking
for no group fails cleanly, and that the roadmap tool's groups are not
in this tree — the split is a property of the parser, not only of the
imports.
"""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.cli import main  # noqa: E402
from cairn_lib.configuration import for_directory  # noqa: E402

# This repository, found the way a command finds it.
HERE = for_directory(Path(__file__))


def help_for(*argv) -> str:
    """``--help`` exits through SystemExit; capture what it printed."""
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        with unittest.TestCase().assertRaises(SystemExit):
            main([*argv, "--help"])
    return output.getvalue()


class HelpNamesTheTreeTest(unittest.TestCase):

    def test_the_top_level_help_names_every_group_cairn_ships(self):
        text = help_for()

        for group in ("adr", "arch", "context", "friction",
                      "guard"):
            self.assertIn(group, text)

    def test_the_group_help_names_every_command_it_owns(self):
        text = help_for("adr")

        for command in ("for", "graph", "rests-on", "check", "list"):
            self.assertIn(command, text)

    def test_the_arch_help_says_where_registries_are_declared(self):
        """Not one project's registries: they are whatever its schema
        declares, and cairn ships with none of its own."""
        text = " ".join(help_for("arch").split())

        self.assertIn("architecture.slices", text)
        self.assertNotIn("frontend/doc/slices", text)


class TheWorkRecordsAreNotHereTest(unittest.TestCase):
    """The half of the split a reader can see from the outside.

    roady holds the roadmap and the tasks. Neither group is in this
    tree, and asking for one is an unknown group rather than a command
    that happens to be missing.
    """

    def test_neither_roadmap_nor_task_is_a_group_of_this_tool(self):
        text = help_for()

        self.assertNotIn("roadmap", text)
        self.assertNotIn("task", text)

    def test_asking_for_one_fails_without_a_traceback(self):
        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit):
            main(["roadmap", "status"])

        self.assertNotIn("Traceback", errors.getvalue())


class TheRecordsAreThisRepositoryTest(unittest.TestCase):
    """The one failure the rest of the suite cannot see.

    Every other test builds its own configuration, so the locations
    this repository declares could point at nothing and the suite would
    stay green while the bare command broke.
    """

    def test_the_declared_corpus_is_the_one_this_repository_holds(self):
        self.assertTrue(HERE.adr_schema.is_file())
        self.assertTrue(HERE.areas.is_file())

    def test_the_declared_registries_are_the_ones_it_holds(self):
        self.assertTrue(HERE.slices.is_file())
        self.assertTrue(HERE.traps.is_file())


class NoGroupTest(unittest.TestCase):

    def test_asking_for_no_group_fails_without_a_traceback(self):
        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as exit:
            main([])

        self.assertNotEqual(0, exit.exception.code)
        self.assertNotIn("Traceback", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
