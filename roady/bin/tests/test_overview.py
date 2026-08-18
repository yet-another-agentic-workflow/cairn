"""Tests for the ``overview`` command and the CSV it writes."""

from __future__ import annotations

import csv
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from test_cli import write_task  # noqa: E402


class OverviewTest(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.output = self.root / "gen" / "tasks.csv"
        self.addCleanup(self.directory.cleanup)

    def generate(self, *extra) -> tuple[int, str]:
        report = io.StringIO()
        with redirect_stdout(report), redirect_stderr(report):
            code = main(["roadmap", "overview", "--roadmap", str(self.root),
                         "--output", str(self.output), *extra])
        return code, report.getvalue()

    def rows(self) -> list[dict]:
        with self.output.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    def test_every_task_becomes_one_row_in_lifecycle_order(self):
        write_task(self.root, "T001", status="backlog", ice=900)
        write_task(self.root, "T002", status="ready", ice=100)

        code, _ = self.generate()

        self.assertEqual(0, code)
        self.assertEqual(["T002", "T001"],
                         [row["id"] for row in self.rows()])

    def test_a_higher_ice_score_comes_first_within_one_status(self):
        write_task(self.root, "T001", ice=100)
        write_task(self.root, "T002", ice=900)

        self.generate()

        self.assertEqual(["T002", "T001"],
                         [row["id"] for row in self.rows()])

    def test_the_description_file_is_carried_into_its_own_column(self):
        write_task(self.root, "T001")
        description = (self.root / "tasks" / "T001-slug"
                       / "10-description.md")
        description.write_text("# Why\n\nBecause.\n", encoding="utf-8")

        self.generate()

        self.assertEqual("# Why\n\nBecause.",
                         self.rows()[0]["description"])

    def test_a_meta_field_the_tools_ignore_still_reaches_the_csv(self):
        write_task(self.root, "T001")
        meta = self.root / "tasks" / "T001-slug" / "00-meta.yml"
        meta.write_text(meta.read_text(encoding="utf-8")
                        + "invented_field: kept\n", encoding="utf-8")

        self.generate()

        self.assertEqual("kept", self.rows()[0]["invented_field"])

    def test_lists_are_flattened_into_one_readable_cell(self):
        write_task(self.root, "T001", depends_on=["T002", "T003"])
        write_task(self.root, "T002", status="done")

        self.generate()

        row = next(row for row in self.rows() if row["id"] == "T001")
        self.assertEqual("T002, T003", row["depends_on"])
        self.assertEqual("backend", row["components"])

    def test_the_derived_column_records_where_the_task_sits(self):
        write_task(self.root, "T001")

        self.generate()

        self.assertEqual("tasks/T001-slug", self.rows()[0]["path"])

    def test_an_inconsistent_task_is_reported_but_still_written(self):
        write_task(self.root, "T001", status="in-review")

        code, report = self.generate()

        self.assertEqual(0, code)
        self.assertEqual(["T001"], [row["id"] for row in self.rows()])
        self.assertIn("unknown status 'in-review'", report)
        self.assertIn("no 10-description.md", report)

    def test_quiet_writes_the_csv_without_the_warnings(self):
        write_task(self.root, "T001", status="in-review")

        code, report = self.generate("--quiet")

        self.assertEqual(0, code)
        self.assertNotIn("warning:", report)
        self.assertEqual(1, len(self.rows()))

    def test_a_task_directory_that_contradicts_its_id_is_reported(self):
        write_task(self.root, "T001")
        directory = self.root / "tasks"
        (directory / "T001-slug").rename(directory / "wrong-name")

        _, report = self.generate()

        self.assertIn("does not start with id 'T001'", report)

    def test_the_csv_lands_in_gen_when_no_output_is_given(self):
        write_task(self.root, "T001")

        report = io.StringIO()
        with redirect_stdout(report), redirect_stderr(report):
            code = main(["roadmap", "overview", "--roadmap", str(self.root)])

        self.assertEqual(0, code)
        self.assertTrue((self.root / "gen" / "tasks.csv").is_file())

    def test_the_former_script_name_still_works_as_an_alias(self):
        write_task(self.root, "T001")

        report = io.StringIO()
        with redirect_stdout(report), redirect_stderr(report):
            code = main(["roadmap", "task-overview",
                         "--roadmap", str(self.root),
                         "--output", str(self.output)])

        self.assertEqual(0, code)
        self.assertEqual(["T001"], [row["id"] for row in self.rows()])

    def test_a_roadmap_without_tasks_reports_instead_of_writing(self):
        code, report = self.generate()

        self.assertEqual(1, code)
        self.assertIn("No tasks directory at", report)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
