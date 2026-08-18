"""Tests for ``roady task touching``: the scan, and what it answers.

The scan reads what a task *says* — its description and its plan — so
every fixture here is text, and what is asserted is which task comes
back for which query. cairn asks this question over the command line,
which is why the JSON shape is pinned here rather than there.
"""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from roady_lib.roadmap.loading import load_roadmap  # noqa: E402
from roady_lib.roadmap.touching import mentions, touching  # noqa: E402

SCHEMA = """\
task:
  statuses: [backlog, ready, in-progress, review, done]
  final: [done]
"""

META = """\
id: {task_id}
title: "Task {task_id}"
status: {status}
epic: E01
milestone: v1
abstract: "abstract"
components: []
depends_on: []
impact: 5
confidence: 5
ease: 5
ICE: 125
"""


def store(**tasks: str) -> Path:
    """A roadmap whose tasks say the paths given as their text."""
    root = Path(tempfile.mkdtemp())
    (root / "schema.yml").write_text(SCHEMA, encoding="utf-8")
    (root / "tasks").mkdir()
    for task_id, text in tasks.items():
        status = "done" if task_id.endswith("_done") else "backlog"
        name = task_id.removesuffix("_done")
        directory = root / "tasks" / f"{name}-slug"
        directory.mkdir()
        (directory / "00-meta.yml").write_text(
            META.format(task_id=name, status=status), encoding="utf-8")
        (directory / "10-description.md").write_text(
            f"# Task {name}\n\n{text}\n", encoding="utf-8")
    return root


class TouchingTestCase(unittest.TestCase):
    """A temporary store, thrown away after each test."""

    def store(self, **tasks: str) -> Path:
        root = store(**tasks)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        return root

    def touching(self, query: str, **tasks: str):
        roadmap = load_roadmap(self.store(**tasks))
        return touching(mentions(roadmap), query)


class TheScanTest(TouchingTestCase):
    """Which task the text brings back, and which it does not."""

    def test_a_task_naming_the_path_is_found(self):
        found = self.touching("frontend/lib/notes/service.dart",
                              F055="It changes frontend/lib/notes/**.")

        self.assertEqual(["F055"], [touch.task.id for touch in found])

    def test_a_task_naming_another_path_is_not(self):
        found = self.touching("frontend/lib/notes/service.dart",
                              B018="It changes backend/src/main/**.")

        self.assertEqual([], list(found))

    def test_a_word_without_a_separator_is_not_a_path(self):
        found = self.touching("notes", F055="It is about notes.")

        self.assertEqual([], list(found))

    def test_a_directory_above_what_a_task_names_overlaps_it(self):
        found = self.touching("frontend/lib",
                              F055="It changes frontend/lib/notes/**.")

        self.assertEqual(["F055"], [touch.task.id for touch in found])

    def test_a_finished_task_is_not_work_anybody_is_in(self):
        found = self.touching("frontend/lib/notes/service.dart",
                              F055_done="It changed frontend/lib/notes/**.")

        self.assertEqual([], list(found))

    def test_what_matched_travels_with_the_task(self):
        found = self.touching("frontend/lib/notes/service.dart",
                              F055="It changes frontend/lib/notes/**.")

        self.assertEqual(("frontend/lib/notes/**",), found[0].matched)


class TheCommandTest(TouchingTestCase):
    """The JSON another tool reads, and the block a person reads."""

    def answer(self, *paths: str, **tasks: str) -> dict:
        root = self.store(**tasks)
        output = io.StringIO()
        with redirect_stdout(output):
            main(["task", "touching", *paths, "--json",
                  "--roadmap", str(root)])
        return json.loads(output.getvalue())

    def test_every_queried_path_gets_a_section_of_its_own(self):
        found = self.answer("frontend/lib/notes", "backend/src",
                            F055="It changes frontend/lib/notes/**.")

        self.assertEqual(["frontend/lib/notes", "backend/src"],
                         [entry["path"] for entry in found["paths"]])

    def test_a_path_no_task_names_answers_with_an_empty_list(self):
        found = self.answer("backend/src",
                            F055="It changes frontend/lib/notes/**.")

        self.assertEqual([], found["paths"][0]["tasks"])

    def test_a_task_carries_every_field_the_caller_prints(self):
        found = self.answer("frontend/lib/notes",
                            F055="It changes frontend/lib/notes/**.")
        task = found["paths"][0]["tasks"][0]

        self.assertEqual("F055", task["id"])
        self.assertEqual("backlog", task["status"])
        self.assertEqual("Task F055", task["title"])
        self.assertEqual("tasks/F055-slug", task["path"])
        self.assertEqual(["frontend/lib/notes/**"], task["matched"])

    def test_the_block_says_so_when_no_task_names_the_path(self):
        root = self.store(F055="It changes frontend/lib/notes/**.")
        output = io.StringIO()
        with redirect_stdout(output):
            main(["task", "touching", "backend/src",
                  "--roadmap", str(root)])

        self.assertIn("no task names this path", output.getvalue())


if __name__ == "__main__":
    unittest.main()
