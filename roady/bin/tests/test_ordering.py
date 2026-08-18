"""Tests for ``status --sort``: which task comes before which, and why."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from test_cli import write_milestone, write_task  # noqa: E402


class SortTest(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def sorted_ids(self, *extra) -> list[str]:
        code, lines, _ = self.list_status(*extra)
        self.assertEqual(0, code)
        return [line.split()[1] for line in lines]

    def list_status(self, *extra) -> tuple[int, list[str], str]:
        out, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(errors):
            code = main(["roadmap", "status",
                         "--roadmap", str(self.root), *extra])
        return code, out.getvalue().splitlines(), errors.getvalue()

    def test_the_default_is_the_milestone_and_status_order(self):
        write_task(self.root, "T001", status="backlog")
        write_task(self.root, "T002", status="ready")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        self.assertEqual(self.sorted_ids(),
                         self.sorted_ids("--sort", "milestone,status"))

    def test_a_sort_key_decides_before_the_implicit_ones(self):
        write_task(self.root, "T001", status="backlog", ice=900)
        write_task(self.root, "T002", status="ready", ice=100)
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        self.assertEqual(["T001", "T002"], self.sorted_ids("--sort", "ice"))

    def test_a_task_without_a_score_never_outranks_a_scored_one(self):
        write_task(self.root, "T001", ice="")
        write_task(self.root, "T002", ice=1)
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        self.assertEqual(["T002", "T001"], self.sorted_ids("--sort", "ice"))

    def test_ties_fall_through_to_the_milestone_task_order(self):
        write_task(self.root, "T001", ice=100)
        write_task(self.root, "T002", ice=100)
        write_milestone(self.root, "v1", "ready", ["T002", "T001"])

        self.assertEqual(["T002", "T001"], self.sorted_ids("--sort", "ice"))

    def test_sorting_by_epic_groups_the_subject_together(self):
        write_task(self.root, "T001", epic="E02")
        write_task(self.root, "T002", epic="E01")
        write_task(self.root, "T003", epic="E02")
        write_milestone(self.root, "v1", "ready", ["T001", "T002", "T003"])

        self.assertEqual(["T002", "T001", "T003"],
                         self.sorted_ids("--sort", "epic"))

    def test_sorting_by_components_groups_the_side_of_the_wire(self):
        write_task(self.root, "T001", components=["frontend"])
        write_task(self.root, "T002", components=["backend"])
        write_task(self.root, "T003", components=[])
        write_milestone(self.root, "v1", "ready", ["T001", "T002", "T003"])

        self.assertEqual(["T002", "T001", "T003"],
                         self.sorted_ids("--sort", "components"))

    def test_dependencies_list_a_task_after_what_it_waits_for(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        self.assertEqual(["T002", "T001"],
                         self.sorted_ids("--sort", "dependencies"))

    def test_dependencies_reach_across_milestones(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002", milestone="v2")
        write_milestone(self.root, "v1", "ready", ["T001"])
        write_milestone(self.root, "v2", "ready", ["T002"])

        self.assertEqual(["T002", "T001"],
                         self.sorted_ids("--sort", "dependencies"))

    def test_free_tasks_keep_the_milestone_task_order(self):
        write_task(self.root, "T001")
        write_task(self.root, "T002")
        write_task(self.root, "T003", depends_on=["T002"])
        write_milestone(self.root, "v1", "ready", ["T003", "T001", "T002"])

        self.assertEqual(["T001", "T002", "T003"],
                         self.sorted_ids("--sort", "dependencies"))

    def test_dependencies_hand_the_remaining_choice_to_the_other_keys(self):
        write_task(self.root, "T001", ice=100)
        write_task(self.root, "T002", ice=900)
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        self.assertEqual(["T002", "T001"],
                         self.sorted_ids("--sort", "dependencies,ice"))

    def test_a_dependency_no_task_defines_orders_nothing(self):
        write_task(self.root, "T001", depends_on=["T404"])
        write_milestone(self.root, "v1", "ready", ["T001"])

        self.assertEqual(["T001"],
                         self.sorted_ids("--sort", "dependencies"))

    def test_a_cycle_keeps_the_tasks_and_says_it_could_not_order_them(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002", depends_on=["T001"])
        write_task(self.root, "T003")
        write_milestone(self.root, "v1", "ready", ["T001", "T002", "T003"])

        code, lines, errors = self.list_status("--sort", "dependencies")

        self.assertEqual(0, code)
        self.assertEqual(["T003", "T001", "T002"],
                         [line.split()[1] for line in lines])
        self.assertIn("dependency cycle", errors)
        self.assertIn("T001, T002", errors)

    def test_quiet_lists_the_cycle_without_the_warning(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002", depends_on=["T001"])
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        _, lines, errors = self.list_status("--sort", "dependencies",
                                            "--quiet")

        self.assertEqual(2, len(lines))
        self.assertEqual("", errors)

    def test_an_unknown_sort_key_names_the_keys_that_exist(self):
        write_task(self.root, "T001")
        write_milestone(self.root, "v1", "ready", ["T001"])

        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit):
            main(["roadmap", "status", "--sort", "priority",
                  "--roadmap", str(self.root)])

        self.assertIn("unknown sort key 'priority'", errors.getvalue())
        self.assertIn("dependencies", errors.getvalue())

    def test_the_marker_judges_the_plan_and_not_the_view(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        _, lines, _ = self.list_status("--details", "--sort",
                                       "dependencies")

        self.assertEqual("T002", lines[0].split()[1])
        self.assertEqual("⚠T002", lines[1].split()[5])


if __name__ == "__main__":
    unittest.main()
