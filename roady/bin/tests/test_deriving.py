"""Tests for ``roady task deriving``: the reverse of an edge.

A task carries ``derives_from: [P00N]``; the record on the other end
carries nothing. So "what came out of this record" is a question about
the store, and cairn asks it over the command line — which is why the
JSON shape is pinned here.
"""

from __future__ import annotations

import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from roady_lib.configuration import for_directory  # noqa: E402
from roady_lib.roadmap.deriving import deriving_tasks  # noqa: E402
from roady_lib.roadmap.loading import load_roadmap  # noqa: E402
from roady_lib.roadmap.model import Roadmap, Task  # noqa: E402

# The fixture store this suite is run against; its F001 carries
# ``derives_from: [P001]``, which is the edge this command is about.
PROJECT = Path(__file__).resolve().parent / "project"
HERE = for_directory(PROJECT)


class DerivingTasksTest(unittest.TestCase):

    def roadmap(self, *tasks):
        return Roadmap(root=Path("."),
                       tasks={task.id: task for task in tasks},
                       milestones=())

    def task(self, task_id, derives_from):
        return Task(id=task_id, name=f"{task_id}-slug",
                    title=f"Task {task_id}", status="ready",
                    milestone=None, epic=None,
                    derives_from=derives_from)

    def test_a_task_deriving_from_the_record_is_found(self):
        roadmap = self.roadmap(self.task("F066", ("P001",)))

        found = deriving_tasks(roadmap, "P001")

        self.assertEqual([link.id for link in found], ["F066"])

    def test_a_task_deriving_from_something_else_is_not(self):
        roadmap = self.roadmap(self.task("F066", ("P004",)))

        self.assertEqual(deriving_tasks(roadmap, "P001"), ())

    def test_the_lookup_ignores_case_on_both_sides(self):
        roadmap = self.roadmap(self.task("F066", ("p001",)))

        self.assertEqual(len(deriving_tasks(roadmap, "P001")), 1)

    def test_tasks_come_back_in_id_order(self):
        roadmap = self.roadmap(self.task("F070", ("P001",)),
                               self.task("F066", ("P001",)))

        found = deriving_tasks(roadmap, "P001")

        self.assertEqual([link.id for link in found], ["F066", "F070"])

    def test_the_roadmap_loader_reads_the_field(self):
        """Without this the reverse edge has no reader on either side."""
        roadmap = load_roadmap(HERE.store)

        self.assertIn("P001", roadmap.task("F001").derives_from)


class TheCommandTest(unittest.TestCase):
    """The JSON cairn reads, and the lines a person reads."""

    def answer(self, record_id: str, *flags: str) -> str:
        output = io.StringIO()
        here = os.getcwd()
        os.chdir(PROJECT)
        try:
            with redirect_stdout(output):
                main(["task", "deriving", record_id, *flags])
        finally:
            os.chdir(here)
        return output.getvalue()

    def test_the_json_names_every_task_and_what_it_is(self):
        found = json.loads(self.answer("P001", "--json"))

        self.assertTrue(found["tasks"])
        for task in found["tasks"]:
            self.assertEqual({"id", "status", "title"}, set(task))

    def test_a_record_nothing_derives_from_answers_with_an_empty_list(self):
        found = json.loads(self.answer("ADR-0099", "--json"))

        self.assertEqual([], found["tasks"])

    def test_the_block_names_the_id_the_status_and_the_title(self):
        self.assertIn("F001  ready  ", self.answer("P001"))


if __name__ == "__main__":
    unittest.main()
