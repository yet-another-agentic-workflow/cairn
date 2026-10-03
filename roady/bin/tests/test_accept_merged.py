"""Tests for accepting work ``main`` already holds.

The arrangement is ``LandingCommandTest``'s — a sibling store, and a
worktree with a home branch of its own — with the task's branch already
merged, which is what an accept that stopped after its merge, or a merge
by hand, leaves behind. The claims that matter most are about what does
not happen: nothing in the worked repository moves.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from roady_lib.exits import EXIT_OK  # noqa: E402
from roady_lib.repository import Commit  # noqa: E402
from roady_lib.roadmap.model import Task  # noqa: E402
from roady_lib.task.cli import EXIT_REFUSED  # noqa: E402
from roady_lib.task.merged import (  # noqa: E402
    MergedWork,
    NamedCommit,
    refusals,
    split_entry,
)
from roady_lib.task.tiers import ARCHIVE_TIER  # noqa: E402
from test_task import write_task  # noqa: E402

MAIN = "main"

REVIEWED = Task(id="T001", name="T001-slug", title="Title of T001",
                status="review", milestone="v1", epic=None,
                path="tasks/T001-slug")

ON_MAIN = NamedCommit(
    entry="keepclone@2cce4b5",
    commit=Commit(hash="2cce4b5ff1e0d9c7a06b3f4e8d2a1b0c9e8f7a65",
                  message="fix(meta): the work\n\nCloses T001"),
    on_main=True)

RECORDED = MergedWork(repository="keepclone", entries=(ON_MAIN.entry,),
                      malformed=(), own=(ON_MAIN,))


class MergedRefusalTest(unittest.TestCase):
    """The rules of this path, over data and no git."""

    def test_a_reviewed_task_whose_commit_main_holds_is_accepted(self):
        self.assertEqual((), refusals(REVIEWED, RECORDED))

    def test_a_task_not_in_review_is_refused(self):
        found = refusals(replace(REVIEWED, status="ready"), RECORDED)

        self.assertEqual(["T001 is ready, not review"],
                         [refusal.reason for refusal in found])

    def test_an_entry_without_a_repository_is_refused(self):
        work = replace(RECORDED, entries=("2cce4b5",),
                       malformed=("2cce4b5",), own=())

        found = refusals(REVIEWED, work)

        self.assertEqual(1, len(found))
        self.assertEqual(("2cce4b5",), found[0].details)

    def test_no_entry_naming_this_repository_is_refused(self):
        work = replace(RECORDED, entries=("cairn@50b4c5c",), own=())

        found = refusals(REVIEWED, work)

        self.assertEqual(1, len(found))
        self.assertIn("keepclone", found[0].reason)

    def test_a_commit_that_does_not_resolve_is_refused(self):
        work = replace(RECORDED, own=(replace(ON_MAIN, commit=None,
                                              on_main=False),))

        found = refusals(REVIEWED, work)

        self.assertEqual(1, len(found))
        self.assertIn("names no commit", found[0].reason)

    def test_a_commit_main_does_not_hold_is_refused(self):
        work = replace(RECORDED, own=(replace(ON_MAIN, on_main=False),))

        found = refusals(REVIEWED, work)

        self.assertEqual(1, len(found))
        self.assertIn(f"not on {MAIN}", found[0].reason)

    def test_every_reason_that_applies_is_reported_at_once(self):
        work = replace(RECORDED, malformed=("x",),
                       own=(replace(ON_MAIN, on_main=False),))

        found = refusals(replace(REVIEWED, status="ready"), work)

        self.assertEqual(3, len(found))

    def test_an_entry_splits_at_its_last_separator(self):
        self.assertEqual(("a@b", "c1"), split_entry("a@b@c1"))
        self.assertIsNone(split_entry("c1"))
        self.assertIsNone(split_entry("keepclone@"))
        self.assertIsNone(split_entry("@c1"))


class AcceptMergedWorkTest(unittest.TestCase):
    """The command, against a branch ``main`` has already taken."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.work = self.home / "keepclone"
        self.store = self.home / "store"
        self.worktree = self.home / "agent1"
        self._make_store()
        self._make_work()

    def git(self, root: Path, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def commit(self, root: Path, message: str) -> str:
        self.git(root, "add", "-A")
        self.git(root, "commit", "--quiet", "-m", message)
        return self.git(root, "rev-parse", "--short=7", "HEAD")

    def _make_store(self) -> None:
        self.store.mkdir()
        write_task(self.store, "T001", "review")
        self.git(self.store, "init", "--quiet")
        self.commit(self.store, "the task")

    def _make_work(self) -> None:
        self.work.mkdir()
        (self.work / ".cairn").mkdir()
        (self.work / ".cairn" / "roady.yml").write_text(
            f"store: {self.store}\n", encoding="utf-8")
        (self.work / "f.txt").write_text("a\n", encoding="utf-8")
        self.git(self.work, "init", "--quiet")
        self.base = self.commit(self.work, "base")
        self.git(self.work, "branch", "-m", MAIN)
        self.git(self.work, "worktree", "add", "--quiet",
                 str(self.worktree), "-b", "agent1")
        self.git(self.worktree, "switch", "--quiet", "-c",
                 "fix/T001-slug", MAIN)
        (self.worktree / "g.txt").write_text("b\n", encoding="utf-8")
        self.tip = self.commit(self.worktree,
                               "fix(meta): the work\n\nCloses T001")
        # Merged before anybody accepted it: HEAD is now level with main.
        self.git(self.work, "merge", "--quiet", "--ff-only",
                 "fix/T001-slug")

    def accept(self, *argv) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(self.worktree)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(["task", "accept", "T001", *argv])
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def worked_repository(self) -> tuple[str, ...]:
        """Everything about the worked repository accepting could move."""
        return (self.git(self.work, "for-each-ref",
                         "--format=%(refname) %(objectname)"),
                self.git(self.worktree, "rev-parse", "--abbrev-ref",
                         "HEAD"),
                self.git(self.worktree, "rev-parse", "HEAD"),
                self.git(self.worktree, "status", "--porcelain"),
                self.git(self.work, "status", "--porcelain"),
                self.git(self.work, "worktree", "list", "--porcelain"))

    def store_state(self) -> tuple[str, str]:
        return (self.git(self.store, "rev-parse", "HEAD"),
                self.git(self.store, "status", "--porcelain"))

    def archived_meta(self) -> Path:
        return (self.store / "tasks" / ARCHIVE_TIER / "T001-slug"
                / "00-meta.yml")

    def test_it_records_the_named_commit_and_closes_the_task(self):
        code, _, errors = self.accept("--sha", f"keepclone@{self.tip}")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertIn("status: done",
                      self.archived_meta().read_text(encoding="utf-8"))
        message = self.git(self.store, "log", "-1", "--format=%B")
        self.assertIn("chore(roadmap): accept T001", message)
        self.assertIn(f"Work: keepclone@{self.tip}", message)
        self.assertIn("Closes T001", message)
        self.assertEqual("", self.git(self.store, "status", "--porcelain"))

    def test_nothing_in_the_worked_repository_moves(self):
        before = self.worked_repository()

        code, _, errors = self.accept("--sha", f"keepclone@{self.tip}")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual(before, self.worked_repository())
        self.assertIn("fix/T001-slug",
                      self.git(self.work, "branch", "--list",
                               "fix/T001-slug"))

    def test_it_says_nothing_was_merged_and_names_no_landing_command(self):
        _, output, _ = self.accept("--sha", f"keepclone@{self.tip}")

        self.assertIn("nothing merged", output)
        for command in ("merge --ff-only", "fetch .", " switch ",
                        "branch --delete"):
            self.assertNotIn(command, output)
        self.assertIn(f"recording keepclone@{self.tip}", output)

    def test_a_commit_main_does_not_hold_is_refused(self):
        self.git(self.worktree, "switch", "--quiet", "-c", "side")
        (self.worktree / "s.txt").write_text("s\n", encoding="utf-8")
        side = self.commit(self.worktree, "side work")
        self.git(self.worktree, "switch", "--quiet", "fix/T001-slug")
        work, store = self.worked_repository(), self.store_state()

        code, output, errors = self.accept("--sha", f"keepclone@{side}")

        self.assertEqual(EXIT_REFUSED, code)
        self.assertIn(f"not on {MAIN}", errors)
        self.assertEqual("", output)
        self.assertEqual(work, self.worked_repository())
        self.assertEqual(store, self.store_state())

    def test_an_entry_it_cannot_check_against_main_is_refused(self):
        for entry in ("cairn@50b4c5c", "keepclone@deadbee",
                      "keepclone@-n", "keepclone@--all", self.tip):
            with self.subTest(sha=entry):
                store = self.store_state()

                code, output, errors = self.accept("--sha", entry)

                self.assertEqual(EXIT_REFUSED, code, msg=errors)
                self.assertEqual("", output)
                self.assertEqual(store, self.store_state())

    def test_another_repository_beside_this_one_is_recorded_as_typed(
            self):
        code, _, errors = self.accept("--sha", f"keepclone@{self.tip}",
                                      "--sha", "cairn@50b4c5c")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertIn(f"Work: keepclone@{self.tip}, cairn@50b4c5c",
                      self.git(self.store, "log", "-1", "--format=%B"))

    def test_a_task_not_in_review_is_refused_on_this_path_too(self):
        meta = self.store / "tasks" / "T001-slug" / "00-meta.yml"
        meta.write_text(meta.read_text(encoding="utf-8").replace(
            "status: review", "status: in-progress"), encoding="utf-8")
        self.commit(self.store, "back to in-progress")
        store = self.store_state()

        code, _, errors = self.accept("--sha", f"keepclone@{self.tip}")

        self.assertEqual(EXIT_REFUSED, code)
        self.assertIn("not review", errors)
        self.assertEqual(store, self.store_state())

    def test_an_uncommitted_change_does_not_refuse_it_and_is_kept(self):
        """Landing refuses an unclean tree because it switches branches
        in it. This path switches nothing."""
        (self.worktree / "scratch.txt").write_text("x\n", encoding="utf-8")

        code, _, errors = self.accept("--sha", f"keepclone@{self.tip}")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertEqual("?? scratch.txt",
                         self.git(self.worktree, "status", "--porcelain"))

    def test_a_detached_head_does_not_refuse_it(self):
        self.git(self.worktree, "switch", "--quiet", "--detach", MAIN)

        code, _, errors = self.accept("--sha", f"keepclone@{self.tip}")

        self.assertEqual(EXIT_OK, code, msg=errors)

    def test_a_dry_run_writes_nothing_in_either_repository(self):
        work, store = self.worked_repository(), self.store_state()

        code, output, _ = self.accept("--sha", f"keepclone@{self.tip}",
                                      "--dry-run")

        self.assertEqual(EXIT_OK, code)
        self.assertIn("nothing merged", output)
        self.assertEqual(work, self.worked_repository())
        self.assertEqual(store, self.store_state())

    def test_named_commits_without_the_footer_warn_and_proceed(self):
        code, _, errors = self.accept("--sha", f"keepclone@{self.base}")

        self.assertEqual(EXIT_OK, code, msg=errors)
        self.assertIn("Closes T001", errors)
        self.assertTrue(self.archived_meta().exists())

    def test_the_footer_on_the_named_commit_silences_the_warning(self):
        _, _, errors = self.accept("--sha", f"keepclone@{self.tip}")

        self.assertNotIn("Closes T001", errors)

    def test_without_sha_it_is_refused_and_the_refusal_names_sha(self):
        store = self.store_state()

        code, output, errors = self.accept()

        self.assertEqual(EXIT_REFUSED, code)
        self.assertIn(f"already reachable from {MAIN}", errors)
        self.assertIn("--sha <repo>@<commit>", errors)
        self.assertEqual("", output)
        self.assertEqual(store, self.store_state())


if __name__ == "__main__":
    unittest.main()
