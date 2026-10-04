"""``--roadmap``: one option, one meaning, every command, every position.

The parse half walks the command tree, so a command added later is held
to it without anybody remembering to. The behaviour half drives the real
entry point against two stores, so the store a command reads and writes
is the one the flag names.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from roady_lib.cli import build_parser, main  # noqa: E402
from roady_lib.exits import EXIT_ERROR, EXIT_OK  # noqa: E402
from test_toolbox import canonical  # noqa: E402

# The fewest arguments each command parses with. A command the walk
# finds and this table does not name fails the test by name, which is
# how a new command is made to say what it takes.
MINIMAL_ARGUMENTS = {
    ("roadmap", "next"): (),
    ("roadmap", "status"): (),
    ("roadmap", "overview"): (),
    ("roadmap", "search"): ("trash",),
    ("roadmap", "store"): (),
    ("rfc", "new"): ("--slug", "s", "--title", "t"),
    ("rfc", "path"): ("RFC001",),
    ("rfc", "check"): (),
    ("rfc", "waiting"): (),
    ("rfc", "show"): ("RFC001",),
    ("rfc", "state"): ("RFC001", "proposed"),
    ("rfc", "perspective"): ("user",),
    ("rfc", "review"): ("RFC001", "--perspective", "user", "--verdict",
                        "accept", "--comment", "c"),
    ("rfc", "outcomes"): (),
    ("rfc", "verdict"): ("RFC001", "--perspective", "maintainer",
                         "--verdict", "accept", "--comment", "c",
                         "--recorded-by", "lead"),
    ("rfc", "signed"): (),
    ("skills", "list"): (),
    ("skills", "path"): ("task-execute",),
    ("skills", "install"): ("links",),
    ("task", "new"): ("--type", "F", "--slug", "s", "--title", "t"),
    ("task", "path"): ("F001",),
    ("task", "touching"): ("lib",),
    ("task", "deriving"): ("P001",),
    ("task", "organize"): (),
    ("task", "place"): ("F001",),
    ("task", "check"): (),
    ("task", "ready"): ("F001",),
    ("task", "start"): ("F001",),
    ("task", "review"): ("F001",),
    ("task", "accept"): ("F001",),
}

NAMED = "elsewhere/roadmap"


def commands() -> list[tuple[str, str]]:
    """Every command the tree registers, aliases left out."""
    return [(group, command)
            for group, group_parser in canonical(build_parser())
            for command, _ in canonical(group_parser)]


def positions(group: str, command: str) -> dict[str, list[str]]:
    """One argv per place the flag may stand."""
    rest = list(MINIMAL_ARGUMENTS[(group, command)])
    flag = ["--roadmap", NAMED]
    return {
        "before the group": [*flag, group, command, *rest],
        "between group and command": [group, *flag, command, *rest],
        "after the command": [group, command, *rest, *flag],
    }


class EveryPositionParsesTest(unittest.TestCase):

    def test_every_command_in_the_tree_has_its_arguments_listed(self):
        missing = set(commands()) - set(MINIMAL_ARGUMENTS)

        self.assertEqual(set(), missing)

    def test_every_command_takes_the_flag_in_every_position(self):
        for group, command in commands():
            for where, argv in positions(group, command).items():
                with self.subTest(command=f"{group} {command}",
                                  where=where):
                    parsed = build_parser().parse_args(argv)

                    self.assertEqual(Path(NAMED), parsed.roadmap)

    def test_a_command_without_the_flag_carries_no_value_for_it(self):
        """What lets a command parser leave a value given before the
        group alone: an absent flag is not a default of None."""
        parsed = build_parser().parse_args(["task", "path", "F001"])

        self.assertFalse(hasattr(parsed, "roadmap"))


class TwoStoresTest(unittest.TestCase):
    """A repository naming one store, and the flag naming another."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        parent = Path(directory.name).resolve()
        self.root = parent / "checkout"
        (self.root / ".cairn").mkdir(parents=True)
        (self.root / ".cairn" / "roady.yml").write_text(
            "store: doc/roadmap\n", encoding="utf-8")
        self.configured = self.root / "doc" / "roadmap"
        self.named = parent / "other"
        self.board(self.configured, "T001", "done")
        self.board(self.named, "T002", "done")
        for repository in (self.root, self.named):
            self.git(repository, "init", "--quiet")
            self.git(repository, "add", "-A")
            self.git(repository, "commit", "--quiet", "-m", "the board")

    def git(self, where: Path, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(where), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def board(self, store: Path, task_id: str, status: str) -> None:
        """One task, finished and still in the working set."""
        task = store / "tasks" / f"{task_id}-slug"
        task.mkdir(parents=True)
        (task / "00-meta.yml").write_text(
            f"id: {task_id}\ntitle: \"Title of {task_id}\"\n"
            f"status: {status}\nmilestone: v1\n", encoding="utf-8")
        milestone = store / "milestones" / "v1-slug"
        milestone.mkdir(parents=True)
        (milestone / "meta.yml").write_text(
            f"id: v1\ntitle: \"v1\"\nstatus: ready\ntasks:\n"
            f"  - {task_id}\n", encoding="utf-8")

    def run_command(self, *argv) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(self.root)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def test_the_flag_before_the_group_is_the_store_read(self):
        code, output, errors = self.run_command(
            "--roadmap", str(self.named), "task", "path", "T002")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual(f"{self.named / 'tasks' / 'T002-slug'}\n", output)

    def test_the_configured_store_is_not_read_when_one_is_named(self):
        code, _, errors = self.run_command(
            "task", "--roadmap", str(self.named), "path", "T001")

        self.assertNotEqual(EXIT_OK, code)
        self.assertIn("T001", errors)

    def test_a_writing_command_writes_the_named_store_alone(self):
        code, output, errors = self.run_command(
            "task", "organize", "--roadmap", str(self.named))

        self.assertEqual(EXIT_OK, code, errors)
        self.assertTrue((self.named / "tasks" / "archive"
                         / "T002-slug").is_dir(), output)
        self.assertTrue((self.configured / "tasks" / "T001-slug").is_dir())

    def test_the_overview_follows_the_named_store(self):
        code, _, errors = self.run_command(
            "--roadmap", str(self.named), "roadmap", "overview")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertTrue((self.named / "gen" / "tasks.csv").is_file())
        self.assertFalse((self.configured / "gen").exists())

    def declare(self, text: str) -> None:
        """What the named store says about itself."""
        (self.named / ".cairn").mkdir()
        (self.named / ".cairn" / "roady.yml").write_text(text,
                                                         encoding="utf-8")

    def test_the_named_store_s_declared_overview_is_where_it_lands(self):
        self.declare("overview: board.csv\n")

        code, _, errors = self.run_command(
            "--roadmap", str(self.named), "roadmap", "overview")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertTrue((self.named / "board.csv").is_file())
        self.assertFalse((self.named / "gen").exists())

    def test_a_write_to_the_named_store_commits_as_its_identity(self):
        self.declare("identity: {name: Named Board, "
                     "email: board@example.com}\n")

        code, output, errors = self.run_command(
            "task", "review", "T002", "--roadmap", str(self.named))

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual("Named Board <board@example.com>",
                         self.git(self.named, "log", "-1",
                                  "--format=%an <%ae>"), output)

    def test_skills_answer_the_same_with_the_flag_as_without(self):
        _, without, _ = self.run_command("skills", "list")
        code, with_flag, errors = self.run_command(
            "--roadmap", str(self.named), "skills", "list")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual(without, with_flag)


class NoConfigurationTest(unittest.TestCase):
    """The flag where no ``roady.yml`` is found: cairn's seam.

    The store's parent stands in for the repository, and that is a
    guess. It is given to the commands cairn asks, which read and print;
    a command acting on a working tree gets none and says so, rather
    than landing, configuring or scanning a tree nobody named.
    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        parent = Path(directory.name).resolve()
        self.outside = parent / "outside"
        self.outside.mkdir()
        self.product = parent / "product"
        self.store = self.product / "doc" / "roadmap"
        task = self.store / "tasks" / "F001-slug"
        task.mkdir(parents=True)
        (task / "00-meta.yml").write_text(
            "id: F001\ntitle: \"Title of F001\"\nstatus: review\n",
            encoding="utf-8")
        (self.product / "doc" / "notes.md").write_text(
            "// as roadmap/" + "tasks/F001-slug/ says\n", encoding="utf-8")
        self.git("init", "--quiet")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "the product and its board")

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.product), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=False,
        )
        return completed.stdout.strip()

    def run_outside(self, *argv) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(self.outside)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main([*argv, "--roadmap", str(self.store)])
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def test_path_prints_relative_to_the_store_s_parent(self):
        code, output, errors = self.run_outside("task", "path", "F001")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual("roadmap/tasks/F001-slug\n", output)

    def test_check_skips_the_scan_rather_than_scan_a_guessed_tree(self):
        code, output, errors = self.run_outside("task", "check")

        self.assertEqual(EXIT_OK, code, output)
        self.assertEqual("no findings\n", output)
        self.assertIn("path references not scanned", errors)

    def test_accept_refuses_rather_than_land_a_guessed_branch(self):
        code, output, errors = self.run_outside("task", "accept", "F001",
                                                "--dry-run")

        self.assertEqual(EXIT_ERROR, code, output)
        self.assertIn("'task accept' reads a working tree", errors)

    def test_install_hook_refuses_rather_than_configure_a_guessed_clone(
            self):
        code, output, errors = self.run_outside("task", "check",
                                                "--install-hook")

        self.assertEqual(EXIT_ERROR, code, output)
        self.assertIn("'task check --install-hook' configures", errors)
        self.assertEqual("", self.git("config", "core.hooksPath"))


if __name__ == "__main__":
    unittest.main()
