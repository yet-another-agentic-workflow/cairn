"""Tests for the ``status`` command and the lines it prints."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from roady_lib.roadmap.listing import status_lines  # noqa: E402
from roady_lib.roadmap.loading import load_roadmap  # noqa: E402
from roady_lib.roadmap.ordering import DEFAULT_SORT, order_tasks  # noqa: E402
from test_cli import write_milestone, write_task  # noqa: E402


class StatusTest(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def list_status(self, *extra) -> tuple[int, list[str], str]:
        out, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(errors):
            code = main(["roadmap", "status",
                         "--roadmap", str(self.root), *extra])
        lines = out.getvalue().splitlines()
        return code, lines, errors.getvalue()

    def fields(self, line: str) -> list[str]:
        return line.split()[:3]

    def holder(self, line: str) -> str:
        return line.split()[3]

    def test_every_task_is_one_line_of_milestone_id_and_status(self):
        write_task(self.root, "T001", status="backlog")
        write_milestone(self.root, "v1", "ready", ["T001"])

        code, lines, _ = self.list_status()

        self.assertEqual(0, code)
        self.assertEqual(1, len(lines))
        self.assertEqual(["v1", "T001", "backlog"],
                         self.fields(lines[0]))
        self.assertIn("Title of T001", lines[0])

    def test_tasks_come_in_milestone_then_lifecycle_then_id_order(self):
        write_task(self.root, "T001", status="backlog")
        write_task(self.root, "T002", status="ready")
        write_task(self.root, "T003", status="ready", milestone="v2")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])
        write_milestone(self.root, "v2", "backlog", ["T003"])

        _, lines, _ = self.list_status()

        self.assertEqual([["v1", "T002", "ready"],
                          ["v1", "T001", "backlog"],
                          ["v2", "T003", "ready"]],
                         [self.fields(line) for line in lines])

    def test_the_milestone_task_order_beats_the_task_id_order(self):
        write_task(self.root, "T001")
        write_task(self.root, "T002")
        write_task(self.root, "T003")
        write_milestone(self.root, "v1", "ready", ["T003", "T001"])

        _, lines, _ = self.list_status()

        self.assertEqual([["v1", "T003", "ready"],
                          ["v1", "T001", "ready"],
                          ["v1", "T002", "ready"]],
                         [self.fields(line) for line in lines])

    def test_a_task_without_a_milestone_keeps_the_column_filled(self):
        write_task(self.root, "T001", milestone="")

        _, lines, _ = self.list_status()

        self.assertEqual(["-", "T001", "ready"], self.fields(lines[0]))

    def test_the_columns_align_across_differing_widths(self):
        write_task(self.root, "T001", status="in-progress")
        write_task(self.root, "T002", status="ready", milestone="v10")
        write_milestone(self.root, "v1", "ready", ["T001"])
        write_milestone(self.root, "v10", "ready", ["T002"])

        _, lines, _ = self.list_status()

        starts = {line.index("T00") for line in lines}
        self.assertEqual(1, len(starts))

    def test_warnings_stay_off_stdout_so_every_line_is_a_task(self):
        write_task(self.root, "T001", status="in-review")

        code, lines, errors = self.list_status()

        self.assertEqual(0, code)
        self.assertEqual(1, len(lines))
        self.assertIn("unknown status 'in-review'", errors)

    def test_quiet_lists_the_tasks_without_the_warnings(self):
        write_task(self.root, "T001", status="in-review")

        _, lines, errors = self.list_status("--quiet")

        self.assertEqual(1, len(lines))
        self.assertEqual("", errors)

    def test_a_roadmap_outside_a_repository_keeps_the_holder_filled(self):
        write_task(self.root, "T001")

        _, lines, _ = self.list_status()

        self.assertEqual("-", self.holder(lines[0]))
        self.assertIn("Title of T001", lines[0])

    def test_a_holder_column_that_cannot_be_read_says_so_on_stderr(self):
        write_task(self.root, "T001")

        code, lines, errors = self.list_status()

        self.assertEqual(0, code)
        self.assertEqual(1, len(lines))
        self.assertIn("who holds a task is unavailable", errors)

    def test_quiet_suppresses_the_unavailable_holder_warning(self):
        write_task(self.root, "T001")

        _, lines, errors = self.list_status("--quiet")

        self.assertEqual(1, len(lines))
        self.assertEqual("", errors)


class HolderColumnTest(unittest.TestCase):
    """The column itself, rendered from holders handed to the listing."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def lines(self, holders: dict, *, details: bool = False) -> list[str]:
        roadmap = load_roadmap(self.root)
        order = order_tasks(roadmap, DEFAULT_SORT)
        return status_lines(roadmap, order.tasks, details, holders)

    def test_a_held_task_names_its_worktree_and_its_branch(self):
        write_task(self.root, "T001")

        lines = self.lines({"T001": ("agent2:feat/T001-slug",)})

        self.assertEqual(["v1", "T001", "ready", "agent2:feat/T001-slug"],
                         lines[0].split()[:4])

    def test_several_holders_are_comma_joined_without_spaces(self):
        write_task(self.root, "T001")

        lines = self.lines({"T001": ("agent1:feat/T001-x", "feat/T001-y")})

        self.assertEqual("agent1:feat/T001-x,feat/T001-y",
                         lines[0].split()[3])

    def test_a_task_nobody_holds_keeps_the_column_filled(self):
        write_task(self.root, "T001")
        write_task(self.root, "T002")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        lines = self.lines({"T001": ("agent2:feat/T001-slug",)})

        self.assertEqual("-", lines[1].split()[3])

    def test_the_holder_sits_before_the_detail_columns(self):
        write_task(self.root, "T001", components=["backend"])

        lines = self.lines({"T001": ("agent2:feat/T001-slug",)},
                           details=True)

        self.assertEqual(["v1", "T001", "ready", "agent2:feat/T001-slug",
                          "backend", "-"],
                         lines[0].split()[:6])

    def test_the_columns_align_across_differing_holder_widths(self):
        write_task(self.root, "T001")
        write_task(self.root, "T002")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        lines = self.lines({"T001": ("agent2:feat/T001-a-long-branch",),
                            "T002": ("feat/T002-x",)})

        starts = {line.index("Title of") for line in lines}
        self.assertEqual(1, len(starts))


class AgedMarkerTest(unittest.TestCase):
    """The mark on a listed line, from the ids handed to the listing."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def lines(self, aged=()) -> list[str]:
        roadmap = load_roadmap(self.root)
        order = order_tasks(roadmap, DEFAULT_SORT)
        return status_lines(roadmap, order.tasks, False, {}, aged)

    def ids(self, aged=()) -> list[str]:
        return [line.split()[1] for line in self.lines(aged)]

    def test_a_task_whose_plan_aged_is_marked_on_the_id(self):
        write_task(self.root, "T001")

        self.assertEqual(["⚠T001"], self.ids(["T001"]))

    def test_a_task_nobody_named_is_left_unmarked(self):
        write_task(self.root, "T001")
        write_task(self.root, "T002")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        self.assertEqual(["⚠T001", "T002"], self.ids(["T001"]))

    def test_nothing_is_marked_when_nothing_is_handed_in(self):
        write_task(self.root, "T001")

        self.assertEqual(["T001"], self.ids())

    def test_the_mark_sits_in_front_so_grep_on_the_id_still_matches(self):
        write_task(self.root, "T001")

        line = self.lines(["T001"])[0]

        self.assertIn("T001", line)
        self.assertEqual(["v1", "⚠T001", "ready", "-"],
                         line.split()[:4])

    def test_a_duplicate_that_also_aged_is_marked_once(self):
        """One glyph: a doubled one would read as a worse problem."""
        write_task(self.root, "T001", name="T001-alpha")
        write_task(self.root, "T001", name="T001-beta")

        self.assertEqual(["⚠T001", "⚠T001"], self.ids(["T001"]))


class StatusDetailsTest(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def list_details(self, *extra) -> list[str]:
        out, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(errors):
            main(["roadmap", "status", "--details", "--roadmap", str(self.root),
                  *extra])
        return out.getvalue().splitlines()

    def detail_fields(self, line: str) -> list[str]:
        """Milestone, id, status, holder, components, dependencies."""
        return line.split()[:6]

    def test_details_name_the_components_and_the_dependencies(self):
        write_task(self.root, "T001", depends_on=["T002"],
                   components=["backend", "frontend"])
        write_task(self.root, "T002", status="done")
        write_milestone(self.root, "v1", "ready", ["T002", "T001"])

        lines = self.list_details()

        self.assertEqual(["v1", "T001", "ready", "-", "backend,frontend",
                          "T002"],
                         self.detail_fields(lines[0]))
        self.assertIn("Title of T001", lines[0])

    def test_the_default_listing_carries_no_detail_columns(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            main(["roadmap", "status", "--roadmap", str(self.root)])
        first = out.getvalue().splitlines()[0]

        self.assertEqual(["v1", "T001", "ready", "-", "Title"],
                         first.split()[:5])

    def test_a_dependency_the_plan_reaches_later_is_marked(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        lines = self.list_details()

        self.assertEqual("⚠T002", self.detail_fields(lines[0])[5])
        self.assertEqual("-", self.detail_fields(lines[1])[5])

    def test_a_dependency_the_plan_reaches_first_is_not_marked(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002")
        write_milestone(self.root, "v1", "ready", ["T002", "T001"])

        lines = self.list_details()

        self.assertEqual("T002", self.detail_fields(lines[1])[5])

    def test_a_dependency_in_a_later_milestone_is_marked(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002", milestone="v2")
        write_milestone(self.root, "v1", "ready", ["T001"])
        write_milestone(self.root, "v2", "ready", ["T002"])

        lines = self.list_details()

        self.assertEqual("⚠T002", self.detail_fields(lines[0])[5])

    def test_a_finished_dependency_is_never_marked(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002", status="done")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        lines = self.list_details()

        self.assertEqual("T002", self.detail_fields(lines[0])[5])

    def test_a_cancelled_dependency_is_marked_wherever_it_is_listed(self):
        write_task(self.root, "T001", status="cancelled")
        write_task(self.root, "T002", milestone="v2", depends_on=["T001"])
        write_milestone(self.root, "v1", "ready", ["T001"])
        write_milestone(self.root, "v2", "ready", ["T002"])

        lines = self.list_details()

        self.assertEqual("T001", self.detail_fields(lines[0])[1])
        self.assertEqual("⚠T001", self.detail_fields(lines[1])[5])

    def test_a_dependency_no_task_defines_is_marked(self):
        write_task(self.root, "T001", depends_on=["T404"])
        write_milestone(self.root, "v1", "ready", ["T001"])

        lines = self.list_details()

        self.assertEqual("⚠T404", self.detail_fields(lines[0])[5])

    def test_a_task_without_details_keeps_the_columns_filled(self):
        write_task(self.root, "T001", components=[])
        write_milestone(self.root, "v1", "ready", ["T001"])

        lines = self.list_details()

        self.assertEqual(["v1", "T001", "ready", "-", "-", "-"],
                         self.detail_fields(lines[0]))

    def test_the_short_flag_asks_for_the_same_columns(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002")
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            main(["roadmap", "status", "-d", "--roadmap", str(self.root)])
        lines = out.getvalue().splitlines()

        self.assertEqual(self.list_details(), lines)

    def test_the_detail_columns_align_across_differing_widths(self):
        write_task(self.root, "T001", components=["backend", "frontend"])
        write_task(self.root, "T002", components=["backend"])
        write_milestone(self.root, "v1", "ready", ["T001", "T002"])

        lines = self.list_details()

        starts = {line.index("Title of") for line in lines}
        self.assertEqual(1, len(starts))


class DuplicateIdTest(unittest.TestCase):
    """An id two directories claim, on the board that used to hide it.

    The harm was not the duplicate: it was that the second task was on
    no board, in no CSV and in no ranking, and the only sign of it went
    to stderr — which is not where the board is read.
    """

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)
        write_task(self.root, "T001", name="T001-alpha")
        write_task(self.root, "T001", status="backlog",
                   name="T001-beta")
        write_task(self.root, "T002")
        write_milestone(self.root, "v1", "ready",
                        ["T001", "T002"])

    def list_status(self) -> tuple[list[str], str]:
        out, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(errors):
            main(["roadmap", "status", "--roadmap", str(self.root)])
        return out.getvalue().splitlines(), errors.getvalue()

    def test_the_loader_keeps_both_of_a_duplicate_pair(self):
        roadmap = load_roadmap(self.root)

        self.assertEqual("T001-alpha", roadmap.task("T001").name)
        self.assertEqual(("T001-beta",),
                         tuple(task.name
                               for task in roadmap.duplicates_of("T001")))

    def test_the_dict_still_answers_with_the_first_of_the_pair(self):
        """Re-keying it would reach dependencies, ranking and the CSV."""
        roadmap = load_roadmap(self.root)

        self.assertEqual(2, len(roadmap.tasks))
        self.assertEqual("ready", roadmap.task("T001").status)

    def test_the_second_is_its_own_line_directly_after_the_first(self):
        lines, _ = self.list_status()

        self.assertEqual(3, len(lines))
        self.assertIn("ready", lines[0])
        self.assertIn("backlog", lines[1])
        self.assertIn("T002", lines[2])

    def test_both_sides_of_the_pair_are_marked(self):
        lines, _ = self.list_status()

        self.assertEqual(["⚠T001", "⚠T001", "T002"],
                         [line.split()[1] for line in lines])

    def test_every_line_still_has_the_same_five_fields(self):
        lines, _ = self.list_status()

        for line in lines:
            with self.subTest(line=line):
                milestone, _, status, holder = line.split()[:4]
                self.assertEqual("v1", milestone)
                self.assertIn(status, ("ready", "backlog"))
                self.assertEqual("-", holder)
                self.assertIn("Title of T00", line)

    def test_the_warning_names_the_other_directory(self):
        _, errors = self.list_status()

        self.assertIn("duplicate id 'T001'", errors)
        self.assertIn("T001-alpha", errors)
        self.assertIn("the board marks both", errors)


if __name__ == "__main__":
    unittest.main()
