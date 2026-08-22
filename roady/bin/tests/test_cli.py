"""Tests that drive the command line against a roadmap on disk."""

from __future__ import annotations

import io
import json
import os
import subprocess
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


class AgedPlanTest(unittest.TestCase):
    """`next` and `status` over a store with a git history of its own.

    A plan is judged against the date git holds for it, so the board
    cannot be written straight to disk: it has to be committed, twice,
    with the dependency's work landing after the plan was written.
    """

    EARLIER = "2026-08-12T09:14:03+02:00"
    LATER = "2026-08-20T17:02:11+02:00"

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)
        self.git("init", "--quiet")
        write_task(self.root, "T002", status="done")
        write_task(self.root, "T001", depends_on=["T002"])
        write_milestone(self.root, "v1", "ready", ["T002", "T001"])
        self.write_record("T001", "30-plan.md")
        self.commit(self.EARLIER)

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

    def write_record(self, task_id: str, name: str,
                     body: str = "") -> None:
        """A record of that task's. ``body`` makes it a rewrite: a
        commit that changed nothing dates nothing."""
        (self.root / "tasks" / f"{task_id}-slug" / name).write_text(
            f"# {task_id} {name}\n{body}", encoding="utf-8")

    def land_the_dependency(self) -> None:
        """T002's result, committed after T001's plan was written."""
        self.write_record("T002", "50-result.md")
        self.commit(self.LATER)

    def run_command(self, *argv) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = main(["roadmap", *argv, "--roadmap", str(self.root)])
        return code, output.getvalue(), errors.getvalue()

    def test_next_names_the_aged_plan_under_the_recommendation(self):
        self.land_the_dependency()

        code, output, _ = self.run_command("next")

        self.assertEqual(0, code)
        self.assertIn("Aged plan:", output)
        self.assertIn("T001: plan older than T002's 50-result.md",
                      output)
        self.assertIn(self.EARLIER, output)
        self.assertIn(self.LATER, output)
        self.assertLess(output.index("Recommended next task:"),
                        output.index("Aged plan:"))

    def test_next_still_recommends_the_task_and_still_exits_zero(self):
        self.land_the_dependency()

        code, output, _ = self.run_command("next")

        self.assertEqual(0, code)
        self.assertIn("T001-slug", output)

    def test_next_says_nothing_when_the_plan_is_the_newer_of_the_two(self):
        """The plan was refreshed against the work that had landed."""
        self.write_record("T002", "50-result.md")
        self.write_record("T001", "30-plan.md", "against T002 as landed")
        self.commit(self.LATER)

        code, output, _ = self.run_command("next")

        self.assertEqual(0, code)
        self.assertNotIn("Aged plan", output)

    def test_the_json_carries_the_finding_beside_its_existing_keys(self):
        self.land_the_dependency()

        code, output, _ = self.run_command("next", "--json")
        payload = json.loads(output)

        self.assertEqual(0, code)
        self.assertEqual("T001-slug", payload["task"])
        self.assertEqual("ready", payload["status"])
        self.assertEqual([], payload["skipped"])
        self.assertEqual([{"id": "T001",
                           "plan_committed": self.EARLIER,
                           "neighbour": "T002",
                           "file": "50-result.md",
                           "file_committed": self.LATER}],
                         payload["aged"])

    def test_the_json_carries_an_empty_list_when_nothing_has_aged(self):
        code, output, _ = self.run_command("next", "--json")

        self.assertEqual(0, code)
        self.assertEqual([], json.loads(output)["aged"])

    def test_status_marks_the_id_of_the_task_whose_plan_aged(self):
        self.land_the_dependency()

        code, output, _ = self.run_command("status")
        marked = [line.split()[1] for line in output.splitlines()]

        self.assertEqual(0, code)
        self.assertEqual(["\u26a0T001", "T002"], marked)

    def test_status_marks_nothing_while_the_plan_is_the_newer_one(self):
        code, output, _ = self.run_command("status")
        marked = [line.split()[1] for line in output.splitlines()]

        self.assertEqual(["T001", "T002"], marked)

    def test_a_neighbour_whose_description_moved_marks_it_too(self):
        """F010's case: a definition changed, and no result exists."""
        self.write_record("T002", "10-description.md")
        self.commit(self.LATER)

        _, output, _ = self.run_command("status")

        self.assertIn("\u26a0T001", output)


class AgingOutsideARepositoryTest(unittest.TestCase):
    """A store git cannot be asked about still prints its board."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)
        write_task(self.root, "T002", status="done")
        write_task(self.root, "T001", depends_on=["T002"])
        write_milestone(self.root, "v1", "ready", ["T002", "T001"])

    def run_command(self, *argv) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = main(["roadmap", *argv, "--roadmap", str(self.root)])
        return code, output.getvalue(), errors.getvalue()

    def test_next_recommends_the_task_and_warns_once(self):
        code, output, errors = self.run_command("next")

        self.assertEqual(0, code)
        self.assertIn("T001-slug", output)
        self.assertEqual(
            1, errors.count("whether a plan has aged is unavailable")
            + output.count("whether a plan has aged is unavailable"))

    def test_next_puts_the_warning_in_the_block_it_already_has(self):
        _, output, _ = self.run_command("next")

        self.assertIn("Warnings:", output)
        self.assertIn("whether a plan has aged is unavailable", output)

    def test_status_lists_every_task_unmarked_and_warns_on_stderr(self):
        code, output, errors = self.run_command("status")

        self.assertEqual(0, code)
        self.assertEqual(2, len(output.splitlines()))
        self.assertNotIn("\u26a0", output)
        self.assertIn("whether a plan has aged is unavailable", errors)

    def test_quiet_suppresses_it_like_every_other_warning(self):
        _, output, errors = self.run_command("status", "--quiet")

        self.assertEqual(2, len(output.splitlines()))
        self.assertEqual("", errors)


def main_output(argv: list[str]) -> tuple[int, str]:
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        code = main(argv)
    return code, output.getvalue()


if __name__ == "__main__":
    unittest.main()
