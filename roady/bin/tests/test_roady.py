"""Tests for the entry point itself, rather than for any one group.

What a group answers is covered beside that group. What is covered here
is the tree the groups hang in: that ``--help`` names them, that asking
for no group fails cleanly, that cairn's groups are not in this tree,
and that the store this repository's configuration names is the one it
holds.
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

from roady_lib.cli import main  # noqa: E402
from roady_lib.configuration import for_directory  # noqa: E402

# The fixture store this suite is run against. roady ships without a
# store of its own: the one it keeps its work in is another repository.
PROJECT = Path(__file__).resolve().parent / "project"
HERE = for_directory(PROJECT)
STORE = HERE.store


def help_for(*argv) -> str:
    """``--help`` exits through SystemExit; capture what it printed."""
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        with unittest.TestCase().assertRaises(SystemExit):
            main([*argv, "--help"])
    return output.getvalue()


class HelpNamesTheTreeTest(unittest.TestCase):

    def test_the_top_level_help_names_both_groups(self):
        text = help_for()

        self.assertIn("roadmap", text)
        self.assertIn("task", text)

    def test_the_group_help_names_every_command_it_owns(self):
        text = help_for("roadmap")

        for command in ("next", "status", "overview"):
            self.assertIn(command, text)

    def test_the_group_help_keeps_the_former_script_name_visible(self):
        self.assertIn("task-overview", help_for("roadmap"))

    def test_the_task_help_names_the_two_questions_cairn_asks(self):
        text = help_for("task")

        self.assertIn("touching", text)
        self.assertIn("deriving", text)


class TheDecisionsAreNotHereTest(unittest.TestCase):
    """The half of the split a reader can see from the outside.

    cairn holds the decisions, the registries and the traps. None of
    its groups is in this tree.
    """

    def test_no_group_of_the_records_tool_is_in_this_tree(self):
        text = help_for()

        for group in ("adr", "arch", "context", "guard"):
            self.assertNotIn(group, text)


class NoGroupTest(unittest.TestCase):

    def test_asking_for_no_group_fails_without_a_traceback(self):
        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as exit:
            main([])

        self.assertNotEqual(0, exit.exception.code)
        self.assertNotIn("Traceback", errors.getvalue())


class WhereTheStoreIsTest(unittest.TestCase):
    """``roadmap store`` is how a document stops naming the path.

    Four skills used to spell it out and each carried a different stale
    version, so what is checked here is the two properties a reader
    builds a path on: it is absolute, and the checkout is not in it.
    """

    def run_command(self, *argv) -> tuple[int, str]:
        out = io.StringIO()
        here = os.getcwd()
        os.chdir(PROJECT)
        try:
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, out.getvalue().strip()

    def test_it_prints_the_store_the_configuration_names(self):
        code, printed = self.run_command("roadmap", "store")

        self.assertEqual(0, code)
        self.assertEqual(str(STORE.resolve()), printed)

    def test_the_printed_path_has_no_checkout_left_in_it(self):
        """'../roadmap' resolves; every path built from it hangs off."""
        _, printed = self.run_command("roadmap", "store")

        self.assertNotIn("..", printed)
        self.assertTrue(Path(printed).is_absolute())

    def test_naming_another_store_prints_that_one(self):
        elsewhere = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, elsewhere, ignore_errors=True)

        _, printed = self.run_command("roadmap", "store",
                                      "--roadmap", str(elsewhere))

        self.assertEqual(str(elsewhere.resolve()), printed)

    def test_printing_a_store_does_not_create_it(self):
        missing = Path(tempfile.mkdtemp()) / "nowhere"

        code, printed = self.run_command("roadmap", "store",
                                         "--roadmap", str(missing))

        self.assertEqual(0, code)
        self.assertFalse(Path(printed).exists())


class ConfiguredStoreTest(unittest.TestCase):
    """The one failure the rest of the suite cannot see.

    Every other test passes ``--roadmap`` or builds its own
    configuration, so the store the fixture declares could point at
    nothing and the suite would stay green while the bare command
    broke.
    """

    def test_the_configured_store_is_the_one_the_fixture_holds(self):
        self.assertTrue((STORE / "schema.yml").is_file(),
                        f"no schema.yml under {STORE}")

    def test_the_configured_store_holds_the_task_directory(self):
        self.assertTrue((STORE / "tasks").is_dir())


if __name__ == "__main__":
    unittest.main()
