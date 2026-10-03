"""Tests for ``task start``: into in-progress, and nothing else touched.

The store is a sibling of the worked repository, as it is in cairn and
keepclone, because the claim that matters is about the pair: after
``ready`` and ``start``, the check the worked repository's pre-commit
hook runs has nothing to say about the task. A hand-set status left in
the wrong tier is what failed that hook, so it is the case most of
these build — and ``start`` refuses it, because a directory still in
the backlog is a plan nobody has read, whatever its status line says.

No string here writes a task's path out in full, so that this file does
not trip the check it exercises.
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

from roady_lib.cli import main  # noqa: E402
from roady_lib.exits import EXIT_OK  # noqa: E402
from roady_lib.roadmap.model import Task  # noqa: E402
from roady_lib.task.cli import EXIT_REFUSED  # noqa: E402
from roady_lib.task.tiers import (  # noqa: E402
    ARCHIVE_TIER,
    BACKLOG_TIER,
    WORKING_SET_TIER,
)
from roady_lib.task.transition import (  # noqa: E402
    IN_PROGRESS_STATUS,
    STARTS_FROM,
    start_refusals,
)
from test_task import write_milestone, write_task  # noqa: E402

FINAL_STATUSES = ("done", "cancelled", "deprecated")


def a_task(status: str, tier: str = WORKING_SET_TIER) -> Task:
    path = Path("tasks", tier, "T001-slug").as_posix()
    return Task(id="T001", name="T001-slug", title="Title of T001",
                status=status, milestone="v1", epic=None, path=path)


class StartRefusalTest(unittest.TestCase):
    """Which statuses and tiers start moves from, over data and no git."""

    def test_every_status_it_starts_from_has_nothing_to_refuse(self):
        for status in ("ready", "review", "blocked", IN_PROGRESS_STATUS):
            with self.subTest(status=status):
                self.assertEqual((), start_refusals(a_task(status)))

    def test_a_backlog_task_is_sent_to_task_ready(self):
        found = start_refusals(a_task("backlog", BACKLOG_TIER))

        self.assertEqual(1, len(found))
        self.assertIn("roady task ready T001", " ".join(found[0].details))

    def test_a_backlog_status_in_the_working_set_is_sent_to_task_ready(self):
        """The status is the other witness: a hand-moved directory with a
        backlog status still has a plan nobody has read."""
        found = start_refusals(a_task("backlog"))

        self.assertEqual(1, len(found))
        self.assertIn("roady task ready T001", " ".join(found[0].details))

    def test_a_directory_in_the_backlog_is_sent_to_ready_whatever_it_says(
            self):
        """A status is one line anybody can edit; the directory is the
        other witness that the plan has not been read."""
        for status in STARTS_FROM:
            with self.subTest(status=status):
                found = start_refusals(a_task(status, BACKLOG_TIER))

                self.assertEqual(1, len(found))
                self.assertIn(f"{BACKLOG_TIER}/", found[0].reason)
                self.assertIn("roady task ready T001",
                              " ".join(found[0].details))

    def test_a_finished_task_is_refused(self):
        for status in FINAL_STATUSES:
            with self.subTest(status=status):
                found = start_refusals(a_task(status, ARCHIVE_TIER))

                self.assertEqual(1, len(found))
                self.assertIn(status, found[0].reason)

    def test_a_directory_in_the_archive_is_refused_whatever_it_says(self):
        for status in STARTS_FROM:
            with self.subTest(status=status):
                found = start_refusals(a_task(status, ARCHIVE_TIER))

                self.assertEqual(1, len(found))
                self.assertIn(f"{ARCHIVE_TIER}/", found[0].reason)
                self.assertNotIn("task ready", " ".join(found[0].details))


class StartFixture(unittest.TestCase):
    """A worked repository, and its store beside it with two tasks."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        home = Path(directory.name).resolve()
        self.work = home / "keepclone"
        self.store = home / "store"
        (self.work / ".cairn").mkdir(parents=True)
        (self.work / ".cairn" / "roady.yml").write_text(
            "store: ../store\n", encoding="utf-8")
        (self.store / ".cairn").mkdir(parents=True)
        (self.store / ".cairn" / "roady.yml").write_text(
            "identity:\n  name: board\n  email: board@example.com\n",
            encoding="utf-8")
        write_milestone(self.store, "v1", "  - T001", "  - T002")
        self.git(self.work, "init", "--quiet")
        self.commit(self.work, "the tree")
        self.git(self.store, "init", "--quiet")

    def arrange(self, status: str, tier: str = WORKING_SET_TIER,
                other: str = "ready",
                other_tier: str = WORKING_SET_TIER) -> None:
        """T001 in [status], sitting in [tier]; T002 likewise."""
        write_task(self.store, "T001", status, tier=tier)
        write_task(self.store, "T002", other, tier=other_tier)
        self.commit(self.store, "the tasks")

    def git(self, where: Path, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(where), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def commit(self, where: Path, message: str) -> None:
        self.git(where, "add", "-A")
        self.git(where, "commit", "--quiet", "-m", message)

    def run_in(self, where: Path, *argv) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(where)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def start(self, task_id: str = "T001") -> tuple[int, str, str]:
        return self.run_in(self.work, "task", "start", task_id)

    def check(self) -> tuple[int, str, str]:
        """What the worked repository's pre-commit hook runs."""
        return self.run_in(self.work, "task", "check")

    def tip_files(self) -> list[str]:
        """Both sides of a rename, so a deletion left behind shows."""
        return self.git(self.store, "show", "--name-only", "--no-renames",
                        "--format=", "HEAD").split()

    def tracked(self) -> str:
        return self.git(self.store, "ls-files", "--", "tasks")

    def meta(self, tier: str = WORKING_SET_TIER) -> str:
        return (self.store / "tasks" / tier / "T001-slug"
                / "00-meta.yml").read_text(encoding="utf-8")


class StartTest(StartFixture):

    def assert_started_from(self, status: str) -> None:
        self.arrange(status)

        code, output, errors = self.start()

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertIn(f"T001: {status} -> {IN_PROGRESS_STATUS}", output)
        self.assertIn(f"status: {IN_PROGRESS_STATUS}", self.meta())
        self.assertTrue(self.tip_files())
        for name in self.tip_files():
            self.assertTrue(name.startswith("tasks/T001-slug/"), name)
        self.assertEqual("chore(roadmap): start T001",
                         self.git(self.store, "log", "-1", "--format=%s"))

    def test_a_ready_task_is_started_and_only_its_directory_committed(
            self):
        self.assert_started_from("ready")

    def test_a_task_sent_back_from_review_is_started(self):
        self.assert_started_from("review")

    def test_a_blocked_task_is_started(self):
        self.assert_started_from("blocked")

    def assert_refused_where_it_stands(self, tier: str,
                                       expected: str) -> None:
        """Refused, exit 2; the store's history, index and tree as they
        were, and the directory still in [tier]."""
        before = self.git(self.store, "rev-parse", "HEAD")
        status_before = self.git(self.store, "status", "--porcelain")

        code, output, errors = self.start()

        self.assertEqual(EXIT_REFUSED, code)
        self.assertIn(expected, errors)
        self.assertEqual("", output)
        self.assertEqual(before, self.git(self.store, "rev-parse", "HEAD"))
        self.assertEqual(status_before,
                         self.git(self.store, "status", "--porcelain"))
        self.assertIn(f"{tier}/T001-slug", self.tracked())

    def test_a_ready_task_left_in_the_backlog_is_refused_and_not_moved(
            self):
        self.arrange("ready", tier=BACKLOG_TIER)

        self.assert_refused_where_it_stands(BACKLOG_TIER,
                                            "roady task ready T001")
        self.assertIn("status: ready", self.meta(BACKLOG_TIER))

    def test_a_hand_set_status_left_in_the_backlog_is_sent_to_ready(self):
        """The shape the hand edit left (D018, T065), with a plan nobody
        has read beside it: committing it is what the backlog gate is
        for, so the status line does not get it past."""
        self.arrange(IN_PROGRESS_STATUS, tier=BACKLOG_TIER)
        plan = self.store / "tasks" / BACKLOG_TIER / "T001-slug" / "p.md"
        plan.write_text("a plan nobody has read\n", encoding="utf-8")

        self.assert_refused_where_it_stands(BACKLOG_TIER,
                                            "roady task ready T001")
        self.assertIn(f"?? tasks/{BACKLOG_TIER}/T001-slug/p.md",
                      self.git(self.store, "status", "--porcelain"))

    def test_a_finished_task_hand_set_back_stays_in_the_archive(self):
        self.arrange(IN_PROGRESS_STATUS, tier=ARCHIVE_TIER)

        self.assert_refused_where_it_stands(ARCHIVE_TIER,
                                            f"{ARCHIVE_TIER}/")

    def test_after_ready_then_start_the_hook_check_has_nothing_to_say(
            self):
        """``ready`` repairs the hand edit's shape, and is the read the
        backlog was waiting for; ``start`` then has nothing to move."""
        for status in ("ready", IN_PROGRESS_STATUS):
            with self.subTest(left_in_the_backlog=status):
                self.setUp()
                self.arrange(status, tier=BACKLOG_TIER)
                refused_before, _, _ = self.check()

                self.run_in(self.work, "task", "ready", "T001")
                started, _, start_errors = self.start()
                code, output, errors = self.check()

                self.assertNotEqual(EXIT_OK, refused_before)
                self.assertEqual(EXIT_OK, started, msg=start_errors)
                self.assertEqual(EXIT_OK, code, msg=output + errors)
                self.assertNotIn("T001", output)
                self.assertIn(f"status: {IN_PROGRESS_STATUS}", self.meta())

    def test_another_tasks_staged_change_stays_staged_and_out(self):
        # T002 hand-set and left in the backlog, by another agent.
        self.arrange("ready", other=IN_PROGRESS_STATUS,
                     other_tier=BACKLOG_TIER)
        plan = self.store / "tasks" / BACKLOG_TIER / "T002-slug" / "p.md"
        plan.write_text("someone else's plan\n", encoding="utf-8")
        self.git(self.store, "add", "--", str(plan))

        code, _, errors = self.start()

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertNotIn("T002", " ".join(self.tip_files()))
        self.assertIn(f"A  tasks/{BACKLOG_TIER}/T002-slug/p.md",
                      self.git(self.store, "status", "--porcelain"))
        self.assertTrue(plan.exists())

    def test_a_backlog_task_is_refused_and_nothing_is_written(self):
        self.arrange("backlog", tier=BACKLOG_TIER)
        before = self.git(self.store, "rev-parse", "HEAD")

        code, output, errors = self.start()

        self.assertEqual(EXIT_REFUSED, code)
        self.assertIn("roady task ready T001", errors)
        self.assertEqual("", output)
        self.assertEqual(before, self.git(self.store, "rev-parse", "HEAD"))
        self.assertEqual("", self.git(self.store, "status", "--porcelain"))
        self.assertIn("status: backlog", self.meta(BACKLOG_TIER))

    def test_a_finished_task_is_refused_and_nothing_is_written(self):
        for status in FINAL_STATUSES:
            with self.subTest(status=status):
                self.setUp()
                self.arrange(status, tier=ARCHIVE_TIER)
                before = self.git(self.store, "rev-parse", "HEAD")

                code, output, errors = self.start()

                self.assertEqual(EXIT_REFUSED, code)
                self.assertIn(status, errors)
                self.assertEqual("", output)
                self.assertEqual(before,
                                 self.git(self.store, "rev-parse", "HEAD"))
                self.assertEqual(
                    "", self.git(self.store, "status", "--porcelain"))

    def test_an_unchanged_in_progress_task_has_nothing_to_commit(self):
        self.arrange(IN_PROGRESS_STATUS)
        before = self.git(self.store, "rev-parse", "HEAD")

        code, output, _ = self.start()

        self.assertEqual(EXIT_OK, code)
        self.assertIn("nothing to commit", output)
        self.assertEqual(before, self.git(self.store, "rev-parse", "HEAD"))

    def test_it_answers_from_inside_the_store(self):
        """It reads no working tree, so a store is a place it runs."""
        self.arrange("ready")

        code, _, errors = self.run_in(self.store, "task", "start", "T001")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertIn(f"status: {IN_PROGRESS_STATUS}", self.meta())

    def test_the_statuses_it_takes_are_the_ones_this_file_tests(self):
        self.assertEqual(
            {"ready", "review", "blocked", IN_PROGRESS_STATUS},
            set(STARTS_FROM))


class SharedMoveTest(StartFixture):
    """``ready`` shares the transition, and so the repair ``start``
    refuses to make."""

    def test_ready_on_a_ready_task_left_in_the_backlog_moves_it(self):
        self.arrange("ready", tier=BACKLOG_TIER)

        code, _, errors = self.run_in(self.work, "task", "ready", "T001")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertNotIn(f"{BACKLOG_TIER}/T001-slug", self.tracked())
        self.assertIn("tasks/T001-slug/00-meta.yml", self.tip_files())


if __name__ == "__main__":
    unittest.main()
