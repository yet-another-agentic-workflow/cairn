"""Tests for what every store write says it committed, and what it left.

The store is a sibling of the worked repository, as it is in cairn and
keepclone, and every command is run from the worked repository. The
claim under each test is that the line agrees with git: what ``carried``
names is what the commit holds, and ``left`` is what ``git status``
still shows — so each one reads the store's git back after the command
rather than trusting the output.

No string here writes a task's path out in full, so that this file does
not trip the check it exercises.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from roady_lib.exits import EXIT_ERROR, EXIT_OK  # noqa: E402
from roady_lib.roadmap.model import FINAL_STATUSES  # noqa: E402
from roady_lib.task.carried import (  # noqa: E402
    Left,
    carried_names,
    left_behind,
    left_by_a_move,
    would_carry,
)
from roady_lib.task.cli import EXIT_REFUSED  # noqa: E402
from roady_lib.task.tiers import (  # noqa: E402
    ARCHIVE_TIER,
    BACKLOG_TIER,
    WORKING_SET_TIER,
)
from roady_lib.task.transition import (  # noqa: E402
    Transition,
    next_command,
)
from test_task import PROJECT, write_milestone, write_task  # noqa: E402

MAIN = "main"

# The board's identity, so a commit made as roady is told from one made
# by the test's own git.
BOARD = "board"

# Who runs a printed commit line by hand: the line names no identity,
# and the machine running the suite may have none configured.
HAND = {"GIT_AUTHOR_NAME": "Hand", "GIT_AUTHOR_EMAIL": "hand@example.com",
        "GIT_COMMITTER_NAME": "Hand",
        "GIT_COMMITTER_EMAIL": "hand@example.com"}

# The statuses the fixture schema allows, which the table has to cover.
EVERY_STATUS = ("backlog", "ready", "blocked", "in-progress", "review",
                "done", "cancelled", "deprecated")


def a_transition(source: str, destination: str, previous: str = "ready",
                 status: str = "review") -> Transition:
    return Transition(task_id="T001", title="Title of T001",
                      previous_status=previous, status=status,
                      source=source, destination=destination)


def carried_line(output: str) -> list[str]:
    """The names a ``carried`` line gives, in its order."""
    line = [line for line in output.splitlines()
            if line.startswith("  carried ")][0]
    return line.removeprefix("  carried ").split(", ")


def would_carry_line(output: str) -> list[str]:
    """The names a dry run's ``would carry`` line gives, in its order."""
    line = [line for line in output.splitlines()
            if line.startswith("  would carry ")][0]
    return line.removeprefix("  would carry ").split(", ")


def account_lines(output: str) -> list[str]:
    """Every line of the two halves, and nothing else."""
    return [line for line in output.splitlines()
            if line.startswith(("  carried ", "  left ", "  would carry "))]


class NextTransitionTest(unittest.TestCase):
    """What commits a left edit, as a table over every status."""

    def test_every_status_answers_with_its_next_transition(self):
        expected = {
            "backlog": "roady task ready T001",
            "ready": "roady task start T001",
            "blocked": "roady task start T001",
            "in-progress": "roady task review T001",
            "review": "roady task accept T001",
        }
        for status in EVERY_STATUS:
            with self.subTest(status=status):
                self.assertEqual(expected.get(status),
                                 next_command("T001", status))

    def test_a_final_status_has_no_transition_to_commit_it(self):
        for status in FINAL_STATUSES:
            with self.subTest(status=status):
                self.assertIsNone(next_command("T001", status))


class TransitionPathsTest(unittest.TestCase):

    def test_the_commit_names_the_task_in_every_tier_source_first(self):
        change = a_transition("tasks/backlog/T001-slug", "tasks/T001-slug",
                              "backlog", "ready")

        self.assertEqual(("tasks/backlog/T001-slug", "tasks/T001-slug",
                          "tasks/archive/T001-slug"), change.paths)

    def test_a_transition_that_does_not_move_still_names_every_tier(self):
        change = a_transition("tasks/T001-slug", "tasks/T001-slug")

        self.assertEqual(("tasks/T001-slug", "tasks/backlog/T001-slug",
                          "tasks/archive/T001-slug"), change.paths)


class ClassificationTest(unittest.TestCase):
    """The pure half: names, and what commits each left path."""

    DIRECTORIES = ("tasks/T001-slug", "tasks/backlog/T001-slug",
                   "tasks/archive/T001-slug")

    def test_both_sides_of_a_move_are_one_name(self):
        names = carried_names(self.DIRECTORIES, (
            "tasks/backlog/T001-slug/00-meta.yml",
            "tasks/T001-slug/00-meta.yml",
            "tasks/T001-slug/40-log.md"))

        self.assertEqual(("00-meta.yml", "40-log.md"), names)

    def test_a_file_outside_the_task_is_named_by_its_store_path_last(self):
        names = carried_names(self.DIRECTORIES, (
            "milestones/v1-slug/meta.yml", "tasks/T001-slug/00-meta.yml"))

        self.assertEqual(("00-meta.yml", "milestones/v1-slug/meta.yml"),
                         names)

    def test_a_left_file_inside_the_task_names_its_next_transition(self):
        left = left_behind(self.DIRECTORIES,
                           ("tasks/T001-slug/40-log.md",), "T001",
                           "in-progress")

        self.assertEqual((Left("tasks/T001-slug/40-log.md",
                               "roady task review T001",
                               ("tasks/T001-slug/40-log.md",)),), left)

    def test_a_left_file_outside_the_task_has_no_roady_command(self):
        left = left_behind(self.DIRECTORIES,
                           ("milestones/v1-slug/meta.yml",), "T001",
                           "ready")

        self.assertIsNone(left[0].committer)
        self.assertEqual(("milestones/v1-slug/meta.yml",), left[0].pathspec)

    def test_a_finished_task_s_file_has_no_roady_command(self):
        left = left_behind(self.DIRECTORIES,
                           ("tasks/archive/T001-slug/x.md",), "T001",
                           "done")

        self.assertIsNone(left[0].committer)

    def test_a_move_git_shows_nothing_of_is_not_left(self):
        self.assertIsNone(left_by_a_move("tasks/backlog/T001-slug",
                                         "tasks/T001-slug", (), "T001",
                                         "ready"))

    def test_a_move_s_pathspec_names_only_the_sides_git_shows(self):
        left = left_by_a_move(
            "tasks/T001-slug", "tasks/archive/T001-slug",
            ("tasks/archive/T001-slug/00-meta.yml",), "T001", "cancelled")

        self.assertEqual(("tasks/archive/T001-slug",), left.pathspec)

    def test_a_name_every_side_of_which_was_deleted_says_so(self):
        names = carried_names(
            self.DIRECTORIES,
            ("tasks/backlog/T001-slug/00-meta.yml",
             "tasks/T001-slug/00-meta.yml",
             "tasks/backlog/T001-slug/gone.md"),
            ("tasks/backlog/T001-slug/00-meta.yml",
             "tasks/backlog/T001-slug/gone.md"))

        self.assertEqual(("00-meta.yml", "gone.md (deleted)"), names)

    def test_a_staged_move_is_left_once_with_both_sides_as_pathspec(self):
        left = left_by_a_move(
            "tasks/T001-slug", "tasks/archive/T001-slug",
            ("tasks/T001-slug/00-meta.yml",
             "tasks/archive/T001-slug/00-meta.yml"), "T001", "done")

        self.assertEqual(Left("tasks/archive/T001-slug/", None,
                              ("tasks/T001-slug",
                               "tasks/archive/T001-slug")), left)

    def test_a_move_would_carry_every_file_of_the_directory(self):
        change = a_transition("tasks/T001-slug", "tasks/archive/T001-slug",
                              "review", "done")

        names = would_carry(change, ("tasks/T001-slug/00-meta.yml",
                                     "tasks/T001-slug/30-plan.md"),
                            ("tasks/T001-slug/50-result.md",))

        self.assertEqual(("00-meta.yml", "30-plan.md", "50-result.md"),
                         names)

    def test_a_status_change_in_place_would_carry_only_what_changes(self):
        change = a_transition("tasks/T001-slug", "tasks/T001-slug",
                              "in-progress", "review")

        names = would_carry(change, ("tasks/T001-slug/30-plan.md",),
                            ("tasks/T001-slug/40-log.md",))

        self.assertEqual(("00-meta.yml", "40-log.md"), names)


class StoreFixture(unittest.TestCase):
    """A worked repository, and a store beside it with three tasks and
    two milestones, all committed."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.work = self.home / "keepclone"
        self.store = self.home / "store"
        (self.work / ".cairn").mkdir(parents=True)
        (self.work / ".cairn" / "roady.yml").write_text(
            "store: ../store\n", encoding="utf-8")
        (self.store / ".cairn").mkdir(parents=True)
        (self.store / ".cairn" / "roady.yml").write_text(
            f"identity:\n  name: {BOARD}\n  email: board@example.com\n",
            encoding="utf-8")
        self.first = write_milestone(self.store, "v1", "  - T001",
                                     "  - T002")
        self.second = write_milestone(self.store, "v2", "  - T003")
        self.git(self.work, "init", "--quiet", f"--initial-branch={MAIN}")
        (self.work / "f.txt").write_text("a\n", encoding="utf-8")
        self.commit(self.work, "the tree")
        self.git(self.store, "init", "--quiet")

    def arrange(self, *tasks: tuple[str, str, str]) -> None:
        """Each (id, status, tier) written and committed in the store."""
        for task_id, status, tier in tasks:
            milestone = {"T001": "v1", "T002": "v1", "T003": "v2"}.get(
                task_id, "")
            write_task(self.store, task_id, status, tier=tier,
                       milestone=milestone)
        self.commit(self.store, "the tasks")

    def git(self, where: Path, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(where), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        # Trailing whitespace only: a porcelain line's leading space is
        # what tells an unstaged edit from a staged one.
        return completed.stdout.rstrip()

    def commit(self, where: Path, message: str) -> str:
        self.git(where, "add", "-A")
        self.git(where, "commit", "--quiet", "-m", message)
        return self.git(where, "rev-parse", "--short=7", "HEAD")

    def roady(self, *argv: str, where: Path | None = None
              ) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(where or self.work)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def tip_files(self) -> list[str]:
        """Both sides of a rename, so a deletion carried shows."""
        return self.git(self.store, "show", "--name-only", "--no-renames",
                        "--format=", "HEAD").split()

    def tip_names(self, name: str = "T001-slug") -> list[str]:
        """The tip's files as a carried line names them."""
        names = set()
        for path in self.tip_files():
            parts = path.split("/")
            names.add("/".join(parts[parts.index(name) + 1:])
                      if name in parts else path)
        return sorted(names)

    def status(self, *paths: str) -> str:
        return self.git(self.store, "status", "--porcelain",
                        "--untracked-files=all", "--", *paths)

    def head(self) -> str:
        return self.git(self.store, "rev-parse", "HEAD")

    def task_file(self, name: str, tier: str = WORKING_SET_TIER,
                  task: str = "T001-slug") -> Path:
        return self.store / "tasks" / tier / task / name


class TransitionReportTest(StoreFixture):

    def test_each_transition_names_what_its_commit_holds_and_left_nothing(
            self):
        cases = (("ready", "backlog", BACKLOG_TIER),
                 ("start", "ready", WORKING_SET_TIER),
                 ("review", "in-progress", WORKING_SET_TIER))
        for verb, status, tier in cases:
            with self.subTest(verb=verb):
                self.setUp()
                self.arrange(("T001", status, tier))
                self.task_file("30-plan.md", tier).write_text(
                    "an untracked record\n", encoding="utf-8")

                code, output, errors = self.roady("task", verb, "T001")

                self.assertEqual(EXIT_OK, code, msg=errors)
                self.assertEqual(self.tip_names(),
                                 sorted(carried_line(output)))
                self.assertIn("30-plan.md", carried_line(output))
                self.assertIn("  left nothing", output.splitlines())
                self.assertEqual("", self.status("tasks"))

    def test_new_names_both_files_and_what_commits_the_fill(self):
        shutil.copy(PROJECT / "doc" / "roadmap" / "schema.yml",
                    self.store / "schema.yml")
        self.arrange()

        code, output, errors = self.roady(
            "task", "new", "--type", "T", "--slug", "a-new-task",
            "--title", "A new task")

        task_id = output.split(":", 1)[0]
        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(["00-meta.yml", "10-description.md"],
                         carried_line(output))
        self.assertIn("  left nothing", output.splitlines())
        self.assertIn(f"roady task place {task_id} commits it when it "
                      f"changes the milestone,\n    roady task ready "
                      f"{task_id} otherwise", output)
        self.assertIn(f"10-description.md, once filled: roady task ready "
                      f"{task_id} commits it", output)
        self.assertEqual("", self.status())

    def test_nothing_to_commit_is_one_sentence_and_no_account(self):
        self.arrange(("T001", "ready", WORKING_SET_TIER))

        code, output, _ = self.roady("task", "ready", "T001")

        self.assertEqual(EXIT_OK, code)
        self.assertIn("nothing to commit; T001 is already ready and its "
                      "files are unchanged", output.splitlines())
        self.assertEqual([], account_lines(output))

    def test_a_transition_to_the_status_it_has_commits_an_edit_beside_it(
            self):
        """Never "unchanged" over a file git shows: the commit names the
        whole directory, so it takes what a left line would name."""
        cases = (("ready", "ready"), ("start", "in-progress"),
                 ("review", "review"))
        for verb, status in cases:
            with self.subTest(verb=verb):
                self.setUp()
                self.arrange(("T001", status, WORKING_SET_TIER))
                self.task_file("10-description.md").write_text(
                    "# edited\n", encoding="utf-8")

                code, output, errors = self.roady("task", verb, "T001")

                self.assertEqual(EXIT_OK, code, msg=errors)
                self.assertNotIn("nothing to commit", output)
                self.assertEqual(["10-description.md"],
                                 carried_line(output))
                self.assertIn("  left nothing", output.splitlines())
                self.assertEqual("", self.status("tasks"))

    def test_another_task_s_staged_change_is_neither_committed_nor_named(
            self):
        self.arrange(("T001", "backlog", BACKLOG_TIER),
                     ("T002", "ready", WORKING_SET_TIER))
        other = self.task_file("30-plan.md", task="T002-slug")
        other.write_text("someone else's plan\n", encoding="utf-8")
        self.git(self.store, "add", "--", str(other))

        code, output, errors = self.roady("task", "ready", "T001")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertNotIn("T002", " ".join(self.tip_files()))
        self.assertNotIn("T002", " ".join(account_lines(output)))
        self.assertIn("A  tasks/T002-slug/30-plan.md", self.status())

    def test_a_deleted_file_is_carried_as_a_deletion_once(self):
        """A rename inside the directory reads as git's --no-renames
        reports it: the old name deleted, the new one carried."""
        directory = write_task(self.store, "T001", "backlog",
                               tier=BACKLOG_TIER)
        (directory / "gone.md").write_text("x\n", encoding="utf-8")
        (directory / "old.md").write_text("y\n", encoding="utf-8")
        self.commit(self.store, "the task")
        (directory / "gone.md").unlink()
        (directory / "old.md").rename(directory / "new.md")

        code, output, errors = self.roady("task", "ready", "T001")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(["00-meta.yml", "10-description.md",
                          "gone.md (deleted)", "new.md",
                          "old.md (deleted)"], carried_line(output))
        self.assertEqual("", self.status("tasks"))

    def test_a_file_the_task_ignores_is_neither_carried_nor_left(self):
        self.arrange(("T001", "in-progress", WORKING_SET_TIER))
        self.task_file(".gitignore").write_text("scratch.bin\n",
                                                encoding="utf-8")
        self.task_file("scratch.bin").write_text("x\n", encoding="utf-8")

        code, output, errors = self.roady("task", "review", "T001")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertIn(".gitignore", carried_line(output))
        self.assertNotIn("scratch.bin", output)
        self.assertIn("  left nothing", output.splitlines())


class OrganizeReportTest(StoreFixture):

    def test_each_move_is_left_with_what_commits_it(self):
        self.arrange(("T001", "ready", BACKLOG_TIER),
                     ("T002", "done", WORKING_SET_TIER))

        code, output, errors = self.roady("task", "organize")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertIn("  left tasks/T001-slug/: roady task start T001 "
                      "commits it", output.splitlines())
        self.assertIn("  left tasks/archive/T002-slug/: no roady command "
                      "commits it; git -C ../store commit -- "
                      "tasks/T002-slug tasks/archive/T002-slug",
                      output.splitlines())
        self.assertEqual(2, len(account_lines(output)))

    def test_the_commit_printed_for_a_never_committed_task_runs(self):
        """git refuses a pathspec naming nothing it knows, and the tier
        a task no commit ever held was in is exactly that."""
        self.arrange(("T001", "ready", WORKING_SET_TIER))
        write_task(self.store, "T002", "cancelled")

        _, output, _ = self.roady("task", "organize")

        line = [line for line in output.splitlines()
                if line.startswith("  left tasks/archive/T002-slug/")][0]
        command = line.split("; ", 1)[1].split()
        message = command.index("commit") + 1
        command[message:message] = ["-m", "by hand"]
        ran = subprocess.run(command, cwd=self.work, capture_output=True,
                             text=True, env={**os.environ, **HAND})
        self.assertEqual(0, ran.returncode, msg=ran.stderr)
        self.assertEqual("", self.status("tasks"))

    def test_the_move_rides_the_next_transition_both_sides(self):
        """organize staged it; a transition that does not move the task
        must still take the deletion, or the store's HEAD holds the
        task in two tiers while ``task check`` reads one."""
        self.arrange(("T001", "ready", BACKLOG_TIER))
        self.roady("task", "organize")

        code, output, errors = self.roady("task", "start", "T001")

        self.assertEqual(EXIT_OK, code, msg=errors)
        tracked = self.git(self.store, "ls-tree", "-r", "--name-only",
                           "HEAD", "--", "tasks")
        self.assertNotIn(f"{BACKLOG_TIER}/T001-slug", tracked)
        self.assertIn("tasks/T001-slug/00-meta.yml", tracked)
        self.assertEqual("", self.status("tasks"))
        self.assertIn("  left nothing", output.splitlines())


class PlaceReportTest(StoreFixture):

    def setUp(self):
        super().setUp()
        self.arrange(("T001", "ready", WORKING_SET_TIER),
                     ("T002", "ready", WORKING_SET_TIER),
                     ("T003", "ready", WORKING_SET_TIER),
                     ("T005", "backlog", BACKLOG_TIER))

    def test_placing_commits_the_list_and_the_field_as_the_board(self):
        code, output, errors = self.roady("task", "place", "T005",
                                          "--milestone", "v1", "--after",
                                          "T001")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(["milestones/v1-slug/meta.yml",
                          f"tasks/{BACKLOG_TIER}/T005-slug/00-meta.yml"],
                         sorted(self.tip_files()))
        self.assertEqual(f"{BOARD} chore(roadmap): place T005",
                         self.git(self.store, "log", "-1",
                                  "--format=%an %s"))
        self.assertEqual(["00-meta.yml", "milestones/v1-slug/meta.yml"],
                         carried_line(output))
        self.assertIn("  left nothing", output.splitlines())
        self.assertEqual("", self.status())

    def test_moving_between_milestones_is_both_lists_and_the_field(self):
        code, _, errors = self.roady("task", "place", "T002",
                                     "--milestone", "v2", "--first")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(["milestones/v1-slug/meta.yml",
                          "milestones/v2-slug/meta.yml",
                          "tasks/T002-slug/00-meta.yml"],
                         sorted(self.tip_files()))

    def test_a_reorder_commits_the_list_alone(self):
        meta = self.task_file("00-meta.yml")
        meta.write_text(meta.read_text(encoding="utf-8")
                        + "impact: 5\n", encoding="utf-8")

        code, output, errors = self.roady("task", "place", "T001",
                                          "--last")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(["milestones/v1-slug/meta.yml"], self.tip_files())
        self.assertEqual(" M tasks/T001-slug/00-meta.yml", self.status())
        self.assertEqual(["milestones/v1-slug/meta.yml"],
                         carried_line(output))
        self.assertEqual(["  left tasks/T001-slug/00-meta.yml: roady task "
                          "start T001 commits it"],
                         [line for line in account_lines(output)
                          if line.startswith("  left ")])

    def test_placing_a_filled_task_leaves_its_description_to_ready(self):
        """task-create's last step: the fields ride place's commit, and
        the description waits for the maintainer's read."""
        meta = self.task_file("00-meta.yml", BACKLOG_TIER, "T005-slug")
        meta.write_text(meta.read_text(encoding="utf-8") + "impact: 3\n",
                        encoding="utf-8")
        self.task_file("10-description.md", BACKLOG_TIER,
                       "T005-slug").write_text("# filled\n",
                                               encoding="utf-8")

        code, output, errors = self.roady("task", "place", "T005",
                                          "--milestone", "v1", "--first")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(["00-meta.yml", "milestones/v1-slug/meta.yml"],
                         carried_line(output))
        self.assertEqual([f"  left tasks/{BACKLOG_TIER}/T005-slug/"
                          f"10-description.md: roady task ready T005 "
                          f"commits it"],
                         [line for line in account_lines(output)
                          if line.startswith("  left ")])
        self.assertEqual(f" M tasks/{BACKLOG_TIER}/T005-slug/"
                         f"10-description.md", self.status())

    def test_taking_an_unplaced_task_out_of_the_plan_changes_nothing(self):
        before = self.head()

        code, output, errors = self.roady("task", "place", "T005",
                                          "--milestone", "none")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertIn("nothing to commit; T005 is already placed there",
                      output)
        self.assertEqual(before, self.head())
        self.assertEqual("", self.status())

    def test_a_placement_that_changes_no_file_commits_nothing(self):
        """Even where the list holds somebody's uncommitted edit: the
        placement did not write it, so it is not this commit's."""
        self.first.write_text(self.first.read_text(encoding="utf-8")
                              + "  # a hand edit\n", encoding="utf-8")
        before = self.head()

        code, output, errors = self.roady("task", "place", "T002",
                                          "--after", "T001")

        self.assertEqual(EXIT_OK, code, msg=errors)
        lines = output.splitlines()
        self.assertIn("nothing to commit; T002 is already placed there",
                      lines)
        self.assertFalse([line for line in lines
                          if line.startswith("  git -C")])
        self.assertIn("  left milestones/v1-slug/meta.yml: no roady "
                      "command commits it; git -C ../store commit -- "
                      "milestones/v1-slug/meta.yml", lines)
        self.assertEqual(before, self.head())
        self.assertEqual(" M milestones/v1-slug/meta.yml", self.status())

    def test_a_no_op_beside_an_edit_to_the_task_does_not_call_it_unchanged(
            self):
        meta = self.task_file("00-meta.yml")
        meta.write_text(meta.read_text(encoding="utf-8") + "impact: 5\n",
                        encoding="utf-8")
        before = self.head()

        code, output, errors = self.roady("task", "place", "T001",
                                          "--first")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertNotIn("unchanged", output)
        self.assertEqual(["nothing to commit; T001 is already placed there",
                          "  left tasks/T001-slug/00-meta.yml: roady task "
                          "start T001 commits it"],
                         output.splitlines()[-2:])
        self.assertEqual(before, self.head())

    def test_another_task_s_uncommitted_edit_is_neither_committed_nor_named(
            self):
        other = self.task_file("30-plan.md", task="T002-slug")
        other.write_text("someone else's plan\n", encoding="utf-8")

        code, output, errors = self.roady("task", "place", "T001",
                                          "--last")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertNotIn("T002-slug", " ".join(self.tip_files()))
        self.assertNotIn("T002-slug", " ".join(account_lines(output)))
        self.assertEqual("?? tasks/T002-slug/30-plan.md", self.status())

    def test_a_refused_placement_writes_and_commits_nothing(self):
        before = self.head()

        code, output, _ = self.roady("task", "place", "T001",
                                     "--milestone", "v2")

        self.assertEqual(EXIT_REFUSED, code)
        self.assertEqual("", output)
        self.assertEqual(before, self.head())
        self.assertEqual("", self.status())


class AcceptReportTest(StoreFixture):
    """A reviewed task whose records the execution left uncommitted,
    and a worktree with its branch: what ``task-execute`` hands over."""

    CORRECTED = "the plan as the execution corrected it\n"

    def setUp(self):
        super().setUp()
        self.arrange(("T001", "review", WORKING_SET_TIER))
        self.task_file("30-plan.md").write_text("the plan as read\n",
                                                encoding="utf-8")
        self.commit(self.store, "the plan")
        self.task_file("30-plan.md").write_text(self.CORRECTED,
                                                encoding="utf-8")
        self.task_file("40-log.md").write_text("the log\n",
                                               encoding="utf-8")
        self.task_file("50-result.md").write_text("the result\n",
                                                  encoding="utf-8")
        self.worktree = self.home / "agent1"
        self.git(self.work, "worktree", "add", "--quiet",
                 str(self.worktree), "-b", "agent1")
        self.git(self.worktree, "switch", "--quiet", "-c",
                 "fix/T001-slug", MAIN)
        (self.worktree / "g.txt").write_text("b\n", encoding="utf-8")
        self.tip = self.commit(self.worktree,
                               "fix(meta): the work\n\nCloses T001")

    def accept(self, *argv: str) -> tuple[int, str, str]:
        return self.roady("task", "accept", "T001", *argv,
                          where=self.worktree)

    def test_the_records_written_after_the_last_commit_are_carried(self):
        code, output, errors = self.accept()

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(self.tip_names(), sorted(carried_line(output)))
        for name in ("30-plan.md", "40-log.md", "50-result.md"):
            self.assertIn(name, carried_line(output))
        self.assertEqual(self.CORRECTED, self.git(
            self.store, "show",
            f"HEAD:tasks/{ARCHIVE_TIER}/T001-slug/30-plan.md") + "\n")
        self.assertIn("  left nothing", output.splitlines())
        self.assertEqual("", self.status())

    def test_a_dry_run_names_what_the_real_run_then_carries(self):
        store = (self.head(), self.status())
        work = self.git(self.work, "for-each-ref",
                        "--format=%(refname) %(objectname)")

        _, rehearsed, _ = self.accept("--dry-run")

        self.assertEqual(store, (self.head(), self.status()))
        self.assertEqual(work, self.git(self.work, "for-each-ref",
                                        "--format=%(refname) %(objectname)"))
        would = [line for line in rehearsed.splitlines()
                 if line.startswith("  would carry ")][0]
        code, output, errors = self.accept()
        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(would.removeprefix("  would carry ").split(", "),
                         carried_line(output))

    def rehearsed_then_carried(self) -> tuple[list[str], list[str]]:
        """What a dry run says it would carry, then what the run did."""
        _, rehearsed, _ = self.accept("--dry-run")
        code, output, errors = self.accept()
        self.assertEqual(EXIT_OK, code, msg=errors)
        return would_carry_line(rehearsed), carried_line(output)

    def test_a_dry_run_names_an_untracked_directory_file_by_file(self):
        art = self.task_file("art")
        art.mkdir()
        (art / "x.txt").write_text("an artifact\n", encoding="utf-8")

        would, carried = self.rehearsed_then_carried()

        self.assertIn("art/x.txt", carried)
        self.assertEqual(would, carried)

    def test_a_dry_run_names_a_deletion_as_the_real_run_does(self):
        self.task_file("30-plan.md").unlink()

        would, carried = self.rehearsed_then_carried()

        self.assertIn("30-plan.md (deleted)", carried)
        self.assertEqual(would, carried)

    def test_a_landing_that_stops_before_the_store_prints_no_account(self):
        # main's worktree holds an untracked g.txt the merge would
        # overwrite, so the merge — the first step — refuses.
        (self.work / "g.txt").write_text("in the way\n", encoding="utf-8")
        before = self.head()

        code, output, errors = self.accept()

        self.assertEqual(EXIT_ERROR, code)
        self.assertEqual([], account_lines(output))
        self.assertNotIn("committed", output)
        self.assertIn("what is left to do:", errors)
        self.assertIn("commit -- tasks/T001-slug", errors)
        self.assertEqual(before, self.head())

    def test_accepting_work_main_holds_prints_the_same_two_halves(self):
        self.git(self.work, "merge", "--quiet", "--ff-only",
                 "fix/T001-slug")

        code, output, errors = self.accept("--sha", f"keepclone@{self.tip}")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(self.tip_names(), sorted(carried_line(output)))
        self.assertIn("40-log.md", carried_line(output))
        self.assertIn("  left nothing", output.splitlines())

    def test_a_merged_dry_run_names_what_the_real_run_then_carries(self):
        self.git(self.work, "merge", "--quiet", "--ff-only",
                 "fix/T001-slug")
        before = (self.head(), self.status())

        _, rehearsed, _ = self.accept("--sha", f"keepclone@{self.tip}",
                                      "--dry-run")

        self.assertEqual(before, (self.head(), self.status()))
        would = [line for line in rehearsed.splitlines()
                 if line.startswith("  would carry ")][0]
        _, output, _ = self.accept("--sha", f"keepclone@{self.tip}")
        self.assertEqual(would.removeprefix("  would carry ").split(", "),
                         carried_line(output))


class NestedStoreTest(StoreFixture):
    """The store inside the worked repository, as the fixture project
    keeps it: one git, whose top is not the store, so every name git
    gives has to be made the store's before a line prints it."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.work = self.home / "keepclone"
        self.store = self.work / "doc" / "roadmap"
        (self.work / ".cairn").mkdir(parents=True)
        (self.work / ".cairn" / "roady.yml").write_text(
            "store: doc/roadmap\n", encoding="utf-8")
        (self.store / ".cairn").mkdir(parents=True)
        (self.store / ".cairn" / "roady.yml").write_text(
            f"identity:\n  name: {BOARD}\n  email: board@example.com\n",
            encoding="utf-8")
        write_milestone(self.store, "v1", "  - T001")
        (self.work / "f.txt").write_text("a\n", encoding="utf-8")
        self.git(self.work, "init", "--quiet", f"--initial-branch={MAIN}")

    def test_a_transition_names_the_files_by_the_store_s_paths(self):
        self.arrange(("T001", "in-progress", WORKING_SET_TIER))
        self.task_file("40-log.md").write_text("the log\n", encoding="utf-8")
        (self.work / "f.txt").write_text("the work\n", encoding="utf-8")

        code, output, errors = self.roady("task", "review", "T001")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(["00-meta.yml", "40-log.md"], carried_line(output))
        self.assertIn("  left nothing", output.splitlines())
        self.assertEqual(" M f.txt", self.git(self.work, "status",
                                               "--porcelain"))

    def test_a_merged_dry_run_names_what_the_real_run_then_carries(self):
        self.arrange(("T001", "review", WORKING_SET_TIER))
        self.git(self.work, "switch", "--quiet", "-c", "fix/T001-slug")
        (self.work / "g.txt").write_text("b\n", encoding="utf-8")
        tip = self.commit(self.work, "fix(meta): the work\n\nCloses T001")
        self.git(self.work, "switch", "--quiet", MAIN)
        self.git(self.work, "merge", "--quiet", "--ff-only",
                 "fix/T001-slug")
        self.task_file("40-log.md").write_text("the log\n", encoding="utf-8")

        _, rehearsed, _ = self.roady("task", "accept", "T001", "--sha",
                                     f"keepclone@{tip}", "--dry-run")
        code, output, errors = self.roady("task", "accept", "T001",
                                          "--sha", f"keepclone@{tip}")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertIn("40-log.md", carried_line(output))
        self.assertEqual(would_carry_line(rehearsed), carried_line(output))


if __name__ == "__main__":
    unittest.main()
