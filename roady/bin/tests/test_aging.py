"""Tests for reporting a plan the work around it has overtaken.

The rules are asserted against a roadmap built in memory and a mapping
standing in for what git said, so every one of them is exercised with
no repository at all. One class below builds a store with a git history
of its own, because what a date means — and that an accepted task dates
all its files alike — is a fact about git rather than about the rules.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.errors import RoadyError  # noqa: E402
from roady_lib.repository import last_commit_date  # noqa: E402
from roady_lib.roadmap.aging import (  # noqa: E402
    PLAN_FILE,
    Aging,
    aged_plans,
    read_aging,
    records_to_read,
)
from roady_lib.roadmap.loading import load_roadmap  # noqa: E402
from roady_lib.roadmap.model import Roadmap, Task  # noqa: E402

RESULT_FILE, DESCRIPTION_FILE = "50-result.md", "10-description.md"

EARLIER = "2026-08-12T09:14:03+02:00"
LATER = "2026-08-20T17:02:11+02:00"

TASK_META = """\
id: {task_id}
title: "Title of {task_id}"
status: {status}
milestone: v1
depends_on: [{depends_on}]
"""


def task(task_id: str, status: str = "ready", depends_on=()) -> Task:
    return Task(id=task_id, name=f"{task_id}-slug",
                title=f"Title of {task_id}", status=status,
                milestone="v1", epic=None, depends_on=tuple(depends_on),
                path=f"tasks/{task_id}-slug")


def board(*tasks: Task) -> Roadmap:
    return Roadmap(Path("/nowhere"), {one.id: one for one in tasks}, ())


class RecordsToReadTest(unittest.TestCase):
    """What git is asked about, which is what the check costs."""

    def test_a_ready_task_asks_for_its_plan_and_its_neighbour_s_files(self):
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="done"))

        records = records_to_read(roadmap, ())

        self.assertEqual((("T001", PLAN_FILE),
                          ("T002", RESULT_FILE),
                          ("T002", PLAN_FILE),
                          ("T002", DESCRIPTION_FILE)), records)

    def test_a_ready_task_with_no_dependencies_asks_git_nothing(self):
        roadmap = board(task("T001"))

        self.assertEqual((), records_to_read(roadmap, ()))

    def test_a_task_that_is_not_ready_asks_git_nothing(self):
        roadmap = board(task("T001", status="backlog",
                             depends_on=["T002"]),
                        task("T002", status="done"))

        self.assertEqual((), records_to_read(roadmap, ()))

    def test_a_dependency_no_task_defines_asks_git_nothing(self):
        roadmap = board(task("T001", depends_on=["T404"]))

        self.assertEqual((), records_to_read(roadmap, ()))

    def test_two_ready_tasks_on_one_neighbour_ask_about_it_once(self):
        roadmap = board(task("T001", depends_on=["T003"]),
                        task("T002", depends_on=["T003"]),
                        task("T003", status="done"))

        records = records_to_read(roadmap, ())

        self.assertEqual(1, len([record for record in records
                                 if record == ("T003", RESULT_FILE)]))

    def test_naming_the_tasks_narrows_it_to_those(self):
        roadmap = board(task("T001", depends_on=["T003"]),
                        task("T002", depends_on=["T003"]),
                        task("T003", status="done"))

        records = records_to_read(roadmap, ("T002",))

        self.assertIn(("T002", PLAN_FILE), records)
        self.assertNotIn(("T001", PLAN_FILE), records)


class AgedPlansTest(unittest.TestCase):
    """The rules, against a mapping standing in for what git said."""

    def dated(self, **records) -> dict:
        """``T002_50_result="..."`` as ``("T002", "50-result.md")``."""
        return {(name.split("_", 1)[0],
                 name.split("_", 1)[1].replace("_", "-") + ".md"): date
                for name, date in records.items()}

    def test_a_plan_older_than_a_dependency_s_result_is_reported(self):
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_50_result=LATER))

        self.assertEqual(1, len(found))
        self.assertEqual("T001", found[0].task_id)
        self.assertEqual("T002", found[0].neighbour_id)
        self.assertEqual(RESULT_FILE, found[0].neighbour_file)
        self.assertEqual(EARLIER, found[0].plan_date)
        self.assertEqual(LATER, found[0].neighbour_date)

    def test_the_line_names_both_ids_both_dates_and_the_file(self):
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_50_result=LATER))

        line = found[0].line
        for named in ("T001", "T002", RESULT_FILE, EARLIER, LATER):
            with self.subTest(named=named):
                self.assertIn(named, line)

    def test_the_two_dates_the_other_way_round_report_nothing(self):
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=LATER, T002_50_result=EARLIER))

        self.assertEqual((), found)

    def test_a_dependency_dated_the_same_moment_reports_nothing(self):
        """The plan was written against work that had already landed."""
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=LATER, T002_50_result=LATER))

        self.assertEqual((), found)

    def test_a_dependency_whose_description_moved_later_reports(self):
        """F010's case: a definition changed, and no result exists."""
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="backlog"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_10_description=LATER))

        self.assertEqual(DESCRIPTION_FILE, found[0].neighbour_file)
        self.assertEqual(LATER, found[0].neighbour_date)

    def test_a_dependency_in_backlog_is_not_exempt(self):
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="backlog"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_30_plan=LATER))

        self.assertEqual(("T002",),
                         tuple(one.neighbour_id for one in found))

    def test_a_task_that_is_not_ready_never_reports(self):
        roadmap = board(task("T001", status="in-progress",
                             depends_on=["T002"]),
                        task("T002", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_50_result=LATER))

        self.assertEqual((), found)

    def test_a_plan_git_has_no_commit_for_is_silent(self):
        """Written this session; `task ready` has not committed it yet."""
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="done"))

        found = aged_plans(roadmap, (),
                           self.dated(T002_50_result=LATER))

        self.assertEqual((), found)

    def test_a_neighbour_git_has_no_commit_for_is_silent(self):
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="done"))

        found = aged_plans(roadmap, (),
                           self.dated(T001_30_plan=EARLIER))

        self.assertEqual((), found)

    def test_files_dated_alike_report_the_result(self):
        """`task accept` moves the directory, so all three share a date."""
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_50_result=LATER,
            T002_30_plan=LATER, T002_10_description=LATER))

        self.assertEqual(1, len(found))
        self.assertEqual(RESULT_FILE, found[0].neighbour_file)

    def test_the_newest_of_the_watched_files_is_the_one_named(self):
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_50_result=EARLIER,
            T002_10_description=LATER))

        self.assertEqual(DESCRIPTION_FILE, found[0].neighbour_file)

    def test_one_finding_per_neighbour_not_per_file(self):
        roadmap = board(task("T001", depends_on=["T002", "T003"]),
                        task("T002", status="done"),
                        task("T003", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_50_result=LATER,
            T002_30_plan=LATER, T003_50_result=LATER))

        self.assertEqual(("T002", "T003"),
                         tuple(one.neighbour_id for one in found))

    def test_findings_come_in_task_then_neighbour_order(self):
        roadmap = board(task("T002", depends_on=["T004", "T003"]),
                        task("T001", depends_on=["T003"]),
                        task("T003", status="done"),
                        task("T004", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_30_plan=EARLIER,
            T003_50_result=LATER, T004_50_result=LATER))

        self.assertEqual([("T001", "T003"), ("T002", "T003"),
                          ("T002", "T004")],
                         [(one.task_id, one.neighbour_id)
                          for one in found])

    def test_a_coupling_no_depends_on_records_is_not_caught(self):
        """Only the recorded edge is walked; nothing guesses at one."""
        roadmap = board(task("T001"), task("T002", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_50_result=LATER))

        self.assertEqual((), found)

    def test_the_board_marks_the_waiting_task_not_the_neighbour(self):
        roadmap = board(task("T001", depends_on=["T002"]),
                        task("T002", status="done"))

        found = aged_plans(roadmap, (), self.dated(
            T001_30_plan=EARLIER, T002_50_result=LATER))

        self.assertEqual(frozenset({"T001"}), Aging(found).task_ids)


class ReadAgingTest(unittest.TestCase):
    """The whole check, against a store with a git history of its own."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "--quiet")

    def git(self, *arguments: str, when: str | None = None) -> str:
        environment = dict(os.environ)
        if when is not None:
            environment["GIT_AUTHOR_DATE"] = when
            environment["GIT_COMMITTER_DATE"] = when
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True, env=environment,
        )
        return completed.stdout.strip()

    def commit(self, when: str) -> None:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "the records", when=when)

    def write(self, task_id: str, status: str = "ready",
              depends_on=(), files=(PLAN_FILE,)) -> Path:
        """A task directory, or more files in one that is already there."""
        directory = self.root / "tasks" / f"{task_id}-slug"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "00-meta.yml").write_text(
            TASK_META.format(task_id=task_id, status=status,
                             depends_on=", ".join(depends_on)),
            encoding="utf-8")
        (directory / DESCRIPTION_FILE).write_text(
            f"# {task_id}\n", encoding="utf-8")
        for name in files:
            (directory / name).write_text(
                f"# {task_id} {name}\n", encoding="utf-8")
        return directory

    def aging(self, *task_ids: str):
        roadmap = load_roadmap(self.root)
        return read_aging(roadmap.root, roadmap, task_ids)

    def test_a_plan_older_than_a_dependency_s_result_is_reported(self):
        self.write("T002", status="done")
        self.write("T001", depends_on=["T002"])
        self.commit(EARLIER)
        self.write("T002", status="done",
                   files=(PLAN_FILE, RESULT_FILE))
        self.commit(LATER)

        found = self.aging().findings

        self.assertEqual(1, len(found))
        self.assertEqual("T001", found[0].task_id)
        self.assertEqual(RESULT_FILE, found[0].neighbour_file)
        self.assertEqual(EARLIER, found[0].plan_date)
        self.assertEqual(LATER, found[0].neighbour_date)

    def test_the_same_store_with_the_dates_the_other_way_is_silent(self):
        self.write("T002", status="done",
                   files=(PLAN_FILE, RESULT_FILE))
        self.commit(EARLIER)
        self.write("T001", depends_on=["T002"])
        self.commit(LATER)

        self.assertEqual((), self.aging().findings)

    def test_one_commit_over_the_whole_directory_reports_the_result(self):
        """What an accepted task looks like: every file, one date."""
        self.write("T001", depends_on=["T002"])
        self.commit(EARLIER)
        self.write("T002", status="done",
                   files=(PLAN_FILE, RESULT_FILE))
        self.commit(LATER)

        found = self.aging().findings

        self.assertEqual(RESULT_FILE, found[0].neighbour_file)

    def test_an_uncommitted_plan_is_silent(self):
        self.write("T002", status="done",
                   files=(PLAN_FILE, RESULT_FILE))
        self.commit(EARLIER)
        self.write("T001", depends_on=["T002"])

        self.assertEqual((), self.aging().findings)

    def test_naming_one_task_reads_only_that_one(self):
        self.write("T002", status="done")
        self.write("T001", depends_on=["T002"])
        self.write("T003", depends_on=["T002"])
        self.commit(EARLIER)
        self.write("T002", status="done",
                   files=(PLAN_FILE, RESULT_FILE))
        self.commit(LATER)

        found = self.aging("T003").findings

        self.assertEqual(("T003",),
                         tuple(one.task_id for one in found))

    def test_a_store_that_is_no_repository_warns_and_finds_nothing(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        outside = Path(directory.name)
        (outside / "tasks" / "T001-slug").mkdir(parents=True)
        (outside / "tasks" / "T001-slug" / "00-meta.yml").write_text(
            TASK_META.format(task_id="T001", status="ready",
                             depends_on="T002"), encoding="utf-8")
        (outside / "tasks" / "T002-slug").mkdir(parents=True)
        (outside / "tasks" / "T002-slug" / "00-meta.yml").write_text(
            TASK_META.format(task_id="T002", status="done",
                             depends_on=""), encoding="utf-8")
        roadmap = load_roadmap(outside)

        aging = read_aging(roadmap.root, roadmap)

        self.assertEqual((), aging.findings)
        self.assertEqual(1, len(aging.warnings))
        self.assertIn("whether a plan has aged is unavailable",
                      aging.warnings[0])

    def test_a_board_with_nothing_ready_asks_git_nothing(self):
        """So a store outside a repository is silent as well as safe."""
        self.write("T001", status="done")
        self.commit(EARLIER)

        self.assertEqual((), self.aging().warnings)


class LastCommitDateTest(unittest.TestCase):
    """The reader the check is built on, and its two answers."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "--quiet")

    def git(self, *arguments: str, when: str | None = None) -> str:
        environment = dict(os.environ)
        if when is not None:
            environment["GIT_AUTHOR_DATE"] = when
            environment["GIT_COMMITTER_DATE"] = when
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True, env=environment,
        )
        return completed.stdout.strip()

    def test_it_answers_with_the_committer_date_of_the_last_commit(self):
        (self.root / "a.md").write_text("one\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "one", when=EARLIER)
        (self.root / "a.md").write_text("two\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "two", when=LATER)

        self.assertEqual(LATER, last_commit_date(self.root, "a.md"))

    def test_a_path_git_holds_no_commit_for_is_none(self):
        (self.root / "a.md").write_text("one\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "one", when=EARLIER)

        self.assertIsNone(last_commit_date(self.root, "gone.md"))

    def test_a_repository_with_no_commit_at_all_is_an_error(self):
        with self.assertRaises(RoadyError):
            last_commit_date(self.root, "a.md")

    def test_a_directory_that_was_moved_dates_from_the_move(self):
        """`task accept` renames with `git mv`, and --follow is never
        passed, so the archived task reads as accepted on that day."""
        (self.root / "tasks").mkdir()
        (self.root / "tasks" / "a.md").write_text("one\n",
                                                  encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "one", when=EARLIER)
        (self.root / "tasks" / "archive").mkdir()
        self.git("mv", "tasks/a.md", "tasks/archive/a.md")
        self.git("commit", "--quiet", "-m", "accepted", when=LATER)

        self.assertEqual(
            LATER, last_commit_date(self.root, "tasks/archive/a.md"))


if __name__ == "__main__":
    unittest.main()
