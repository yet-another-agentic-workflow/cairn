"""Tests for the entry point itself, rather than for any one group.

What a group answers is covered beside that group. What is covered here
is the tree the groups hang in: that ``--help`` names them, that asking
for no group fails cleanly, and that the roadmap the tool defaults to is
the one in this repository.
"""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.cli import main  # noqa: E402
from cairn_lib.roadmap.loading import DEFAULT_ROADMAP_ROOT  # noqa: E402


def help_for(*argv) -> str:
    """``--help`` exits through SystemExit; capture what it printed."""
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        with unittest.TestCase().assertRaises(SystemExit):
            main([*argv, "--help"])
    return output.getvalue()


class HelpNamesTheTreeTest(unittest.TestCase):

    def test_the_top_level_help_names_the_roadmap_group(self):
        self.assertIn("roadmap", help_for())

    def test_the_group_help_names_every_command_it_owns(self):
        text = help_for("roadmap")

        for command in ("next", "status", "overview"):
            self.assertIn(command, text)

    def test_the_group_help_keeps_the_former_script_name_visible(self):
        self.assertIn("task-overview", help_for("roadmap"))


class NoGroupTest(unittest.TestCase):

    def test_asking_for_no_group_fails_without_a_traceback(self):
        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as exit:
            main([])

        self.assertNotEqual(0, exit.exception.code)
        self.assertNotIn("Traceback", errors.getvalue())


class DefaultRoadmapTest(unittest.TestCase):
    """The one failure the rest of the suite cannot see.

    Every other test passes ``--roadmap``, so the default could point at
    nothing and the suite would stay green while the bare command broke.
    """

    def test_the_default_roadmap_is_the_one_in_this_repository(self):
        self.assertTrue((DEFAULT_ROADMAP_ROOT / "schema.yml").is_file(),
                        f"no schema.yml under {DEFAULT_ROADMAP_ROOT}")

    def test_the_default_roadmap_holds_the_task_directory(self):
        self.assertTrue((DEFAULT_ROADMAP_ROOT / "tasks").is_dir())


if __name__ == "__main__":
    unittest.main()
