"""Tests for matching branches to tasks, with no git repository."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.repository import Checkout  # noqa: E402
from roady_lib.roadmap.holders import holders_by_task  # noqa: E402


def checked_out(branch: str, worktree: str) -> Checkout:
    return Checkout(branch=branch, worktree=Path("{workspace}") /
                    worktree)


def only_a_branch(branch: str) -> Checkout:
    return Checkout(branch=branch, worktree=None)


class HoldersByTaskTest(unittest.TestCase):

    def test_a_branch_in_a_worktree_names_the_directory_and_the_branch(self):
        checkouts = [checked_out("doc/F062-show-who-holds-a-task",
                                 "keepclone-agent2")]

        holders = holders_by_task(["F062"], checkouts)

        self.assertEqual(
            {"F062": ("keepclone-agent2:doc/F062-show-who-holds-a-task",)},
            holders)

    def test_a_branch_no_worktree_holds_shows_the_branch_alone(self):
        checkouts = [only_a_branch("doc/F013-conflict-copies")]

        holders = holders_by_task(["F013"], checkouts)

        self.assertEqual({"F013": ("doc/F013-conflict-copies",)}, holders)

    def test_a_task_no_branch_names_is_absent(self):
        checkouts = [checked_out("main", "keepclone")]

        holders = holders_by_task(["F062", "T020"], checkouts)

        self.assertEqual({}, holders)

    def test_several_branches_on_one_task_come_in_branch_order(self):
        checkouts = [only_a_branch("feat/F013-x-2"),
                     checked_out("feat/F013-x", "keepclone-agent1")]

        holders = holders_by_task(["F013"], checkouts)

        self.assertEqual(
            {"F013": ("keepclone-agent1:feat/F013-x", "feat/F013-x-2")},
            holders)

    def test_a_longer_id_starting_with_the_same_digits_does_not_match(self):
        checkouts = [only_a_branch("feat/F0620-elsewhere")]

        holders = holders_by_task(["F062"], checkouts)

        self.assertEqual({}, holders)

    def test_an_id_stuck_to_a_word_does_not_match(self):
        checkouts = [only_a_branch("feat/xF062-elsewhere")]

        holders = holders_by_task(["F062"], checkouts)

        self.assertEqual({}, holders)

    def test_a_lower_case_branch_names_the_same_task(self):
        checkouts = [only_a_branch("feat/f062-something")]

        holders = holders_by_task(["F062"], checkouts)

        self.assertEqual({"F062": ("feat/f062-something",)}, holders)

    def test_a_branch_naming_two_tasks_holds_both(self):
        checkouts = [only_a_branch("fix/F013-and-F052")]

        holders = holders_by_task(["F013", "F052"], checkouts)

        self.assertEqual({"F013": ("fix/F013-and-F052",),
                          "F052": ("fix/F013-and-F052",)}, holders)

    def test_a_finished_task_still_shows_a_branch_left_behind(self):
        checkouts = [only_a_branch("feat/F001-done-long-ago")]

        holders = holders_by_task(["F001"], checkouts)

        self.assertEqual({"F001": ("feat/F001-done-long-ago",)}, holders)

    def test_a_branch_naming_no_known_task_is_nobody_s_holder(self):
        checkouts = [checked_out("keepclone-agent3", "keepclone-agent3"),
                     checked_out("main", "keepclone")]

        holders = holders_by_task(["F062"], checkouts)

        self.assertEqual({}, holders)

    def test_the_id_may_end_the_branch_name(self):
        checkouts = [only_a_branch("feat/F062")]

        holders = holders_by_task(["F062"], checkouts)

        self.assertEqual({"F062": ("feat/F062",)}, holders)


if __name__ == "__main__":
    unittest.main()
