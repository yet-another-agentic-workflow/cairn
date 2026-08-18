"""Tests that drive the command line against a roadmap on disk."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from roady_lib.roadmap.loading import RoadmapError, load_roadmap  # noqa: E402

TASK_META = """\
id: {task_id}
title: "Title of {task_id}"
status: {status}
epic: {epic}
milestone: {milestone}
abstract: "abstract"
components: [{components}]
depends_on: [{depends_on}]
impact: 5
confidence: 5
ease: 5
ICE: {ice}
evidence_confidence: 5
consistency: 5
"""

MILESTONE_META = """\
id: {milestone_id}
title: "Milestone {milestone_id}"
status: {status}
tasks:
{tasks}
"""

def write_task(root: Path, task_id: str, status: str = "ready",
               milestone: str = "v1", depends_on=(), ice: int = 100,
               components=("backend",), epic: str = "E01",
               name: str = "") -> None:
    """One task on disk. ``name`` names the directory, for the tests
    that need two directories claiming one id."""
    directory = root / "tasks" / (name or f"{task_id}-slug")
    directory.mkdir(parents=True)
    (directory / "00-meta.yml").write_text(TASK_META.format(
        task_id=task_id, status=status, milestone=milestone,
        depends_on=", ".join(depends_on), ice=ice, epic=epic,
        components=", ".join(components),
    ), encoding="utf-8")


def write_milestone(root: Path, milestone_id: str, status: str,
                    tasks=()) -> None:
    directory = root / "milestones" / f"{milestone_id}-slug"
    directory.mkdir(parents=True)
    listing = "\n".join(f"  - {task_id}" for task_id in tasks)
    (directory / "meta.yml").write_text(MILESTONE_META.format(
        milestone_id=milestone_id, status=status, tasks=listing,
    ), encoding="utf-8")


class RoadmapOnDiskTest(unittest.TestCase):

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def run_command(self, *argv) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = main(["roadmap", *argv, "--roadmap", str(self.root)])
        return code, output.getvalue()

    def test_next_reports_the_first_unblocked_task_of_milestone_one(self):
        write_task(self.root, "T001", depends_on=["T002"])
        write_task(self.root, "T002", status="backlog", milestone="v2")
        write_milestone(self.root, "v1", "ready", ["T001"])
        write_milestone(self.root, "v2", "backlog", ["T002"])

        code, output = self.run_command("next")

        self.assertEqual(0, code)
        self.assertIn("T002-slug", output)
        self.assertIn("Skipped:", output)
        self.assertIn("depends on T002 (backlog), which is not done",
                      output)

    def test_json_output_carries_the_documented_fields(self):
        write_task(self.root, "T001")
        write_milestone(self.root, "v1", "ready", ["T001"])

        code, output = self.run_command("next", "--json")
        payload = json.loads(output)

        self.assertEqual(0, code)
        self.assertEqual("T001-slug", payload["task"])
        self.assertEqual("ready", payload["status"])
        self.assertEqual("v1", payload["milestone"])
        self.assertEqual("task-execute", payload["recommended_action"])
        self.assertEqual([], payload["skipped"])
        self.assertTrue(payload["reason"])

    def test_a_roadmap_with_nothing_to_do_exits_with_code_two(self):
        write_task(self.root, "T001", status="done")
        write_milestone(self.root, "v1", "ready", ["T001"])

        code, output = self.run_command("next")

        self.assertEqual(2, code)
        self.assertIn("No task can be recommended.", output)

    def test_a_status_outside_the_vocabulary_is_reported(self):
        write_task(self.root, "T001", status="in-review")
        write_milestone(self.root, "v1", "ready", ["T001"])

        code, output = self.run_command("next")

        self.assertEqual(2, code)
        self.assertIn("unknown status 'in-review'", output)

    def test_the_task_directory_alone_says_nothing_about_status(self):
        write_task(self.root, "T001", status="backlog")
        write_milestone(self.root, "v1", "ready", ["T001"])

        roadmap = load_roadmap(self.root)

        self.assertEqual("backlog", roadmap.tasks["T001"].status)
        self.assertEqual("tasks/T001-slug", roadmap.tasks["T001"].path)

    def test_a_missing_roadmap_directory_reports_where_it_looked(self):
        missing = self.root / "not-here"

        code, output = main_output(
            ["roadmap", "next", "--roadmap", str(missing)])

        self.assertEqual(1, code)
        self.assertIn(str(missing), output)

    def test_an_empty_roadmap_explains_the_layout_it_expected(self):
        (self.root / "tasks").mkdir()

        with self.assertRaises(RoadmapError) as error:
            load_roadmap(self.root)

        self.assertIn("00-meta.yml", str(error.exception))

    def test_unparsable_metadata_names_the_file_that_failed(self):
        write_task(self.root, "T001")
        broken = self.root / "tasks" / "T001-slug" / "00-meta.yml"
        broken.write_text("id: [unclosed\n", encoding="utf-8")

        with self.assertRaises(RoadmapError) as error:
            load_roadmap(self.root)

        self.assertIn("00-meta.yml", str(error.exception))


def main_output(argv: list[str]) -> tuple[int, str]:
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        code = main(argv)
    return code, output.getvalue()


if __name__ == "__main__":
    unittest.main()
