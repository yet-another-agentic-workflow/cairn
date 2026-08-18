"""Tests for the ranking logic: which task comes next, and why."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.roadmap.model import Milestone, Roadmap, Task  # noqa: E402
from roady_lib.roadmap.ranking import (  # noqa: E402
    dependency_blockers,
    rank_tasks,
    recommend_next,
)


def make_task(task_id: str, status: str = "ready", milestone="v1",
              depends_on=(), ice=None, impact=None) -> Task:
    return Task(
        id=task_id,
        name=f"{task_id}-slug",
        title=f"Title of {task_id}",
        status=status,
        milestone=milestone,
        epic="E01",
        depends_on=tuple(depends_on),
        ice=ice,
        impact=impact,
    )


def make_milestone(milestone_id: str, status: str = "ready",
                   tasks=()) -> Milestone:
    return Milestone(
        id=milestone_id,
        name=f"{milestone_id}-slug",
        title=f"Milestone {milestone_id}",
        status=status,
        tasks=tuple(tasks),
    )


def make_roadmap(tasks, milestones=()) -> Roadmap:
    """A roadmap with its milestones in the order loading would use."""
    ordered = tuple(sorted(milestones, key=Milestone.order_key))
    return Roadmap(
        root=Path("/nowhere"),
        tasks={task.id: task for task in tasks},
        milestones=ordered,
    )


class TaskOrderTest(unittest.TestCase):

    def test_a_ready_task_outranks_a_backlog_task(self):
        roadmap = make_roadmap(
            [make_task("T002", status="backlog"),
             make_task("T001", status="ready")],
            [make_milestone("v1")],
        )

        recommendation = recommend_next(roadmap)

        self.assertEqual("T001", recommendation.candidate.task.id)

    def test_a_blocked_task_ranks_below_every_other_status(self):
        roadmap = make_roadmap(
            [make_task("T001", status="blocked"),
             make_task("T002", status="backlog")],
            [make_milestone("v1")],
        )

        ranked = rank_tasks(roadmap)

        self.assertEqual(["T002", "T001"],
                         [entry.task.id for entry in ranked])

    def test_an_earlier_milestone_beats_a_higher_score_later_on(self):
        roadmap = make_roadmap(
            [make_task("T001", milestone="v1", ice=10),
             make_task("T002", milestone="v2", ice=900)],
            [make_milestone("v1", status="ready"),
             make_milestone("v2", status="backlog")],
        )

        recommendation = recommend_next(roadmap)

        self.assertEqual("T001", recommendation.candidate.task.id)

    def test_milestones_of_equal_status_order_v2_before_v10(self):
        roadmap = make_roadmap(
            [make_task("T001", milestone="v10"),
             make_task("T002", milestone="v2")],
            [make_milestone("v10", status="backlog"),
             make_milestone("v2", status="backlog")],
        )

        recommendation = recommend_next(roadmap)

        self.assertEqual("T002", recommendation.candidate.task.id)

    def test_the_milestone_task_order_outranks_the_ice_score(self):
        roadmap = make_roadmap(
            [make_task("T001", ice=10), make_task("T002", ice=900)],
            [make_milestone("v1", tasks=["T001", "T002"])],
        )

        recommendation = recommend_next(roadmap)

        self.assertEqual("T001", recommendation.candidate.task.id)

    def test_the_ice_score_decides_between_unlisted_tasks(self):
        roadmap = make_roadmap(
            [make_task("T001", ice=10), make_task("T002", ice=900)],
            [make_milestone("v1")],
        )

        recommendation = recommend_next(roadmap)

        self.assertEqual("T002", recommendation.candidate.task.id)

    def test_a_missing_ice_score_never_outranks_a_present_one(self):
        roadmap = make_roadmap(
            [make_task("T001", ice=None), make_task("T002", ice=1)],
            [make_milestone("v1")],
        )

        recommendation = recommend_next(roadmap)

        self.assertEqual("T002", recommendation.candidate.task.id)

    def test_impact_breaks_a_tie_when_no_task_has_an_ice_score(self):
        roadmap = make_roadmap(
            [make_task("T001", impact=1), make_task("T002", impact=9)],
            [make_milestone("v1")],
        )

        recommendation = recommend_next(roadmap)

        self.assertEqual("T002", recommendation.candidate.task.id)

    def test_equally_ranked_tasks_fall_back_to_the_task_id(self):
        roadmap = make_roadmap(
            [make_task("T010"), make_task("T002")],
            [make_milestone("v1")],
        )

        ranked = rank_tasks(roadmap)

        self.assertEqual(["T002", "T010"],
                         [entry.task.id for entry in ranked])

    def test_a_task_without_a_milestone_ranks_after_planned_work(self):
        roadmap = make_roadmap(
            [make_task("T001", milestone=None, ice=900),
             make_task("T002", milestone="v1", ice=1)],
            [make_milestone("v1")],
        )

        recommendation = recommend_next(roadmap)

        self.assertEqual("T002", recommendation.candidate.task.id)


class FinishedTaskTest(unittest.TestCase):

    def test_done_cancelled_and_deprecated_tasks_are_never_ranked(self):
        roadmap = make_roadmap(
            [make_task("T001", status="done"),
             make_task("T002", status="cancelled"),
             make_task("T003", status="deprecated")],
            [make_milestone("v1")],
        )

        self.assertEqual([], rank_tasks(roadmap))

    def test_a_roadmap_of_finished_work_recommends_nothing(self):
        roadmap = make_roadmap([make_task("T001", status="done")])

        recommendation = recommend_next(roadmap)

        self.assertIsNone(recommendation.candidate)
        self.assertIn("done", recommendation.reason)


class DependencyTest(unittest.TestCase):

    def test_a_task_waiting_on_unfinished_work_is_skipped(self):
        roadmap = make_roadmap(
            [make_task("T001", depends_on=["T002"]),
             make_task("T002", status="backlog")],
            [make_milestone("v1", tasks=["T001", "T002"])],
        )

        recommendation = recommend_next(roadmap)

        self.assertEqual("T002", recommendation.candidate.task.id)
        self.assertEqual(["T001"],
                         [entry.task.id
                          for entry in recommendation.skipped])
        self.assertIn("depends on T002 (backlog), which is not done",
                      recommendation.skipped[0].blockers)

    def test_a_task_whose_dependencies_are_done_is_recommended(self):
        roadmap = make_roadmap(
            [make_task("T001", depends_on=["T002"]),
             make_task("T002", status="done")],
            [make_milestone("v1", tasks=["T001", "T002"])],
        )

        recommendation = recommend_next(roadmap)

        self.assertEqual("T001", recommendation.candidate.task.id)
        self.assertEqual((), recommendation.skipped)

    def test_a_dependency_on_cancelled_work_can_never_be_satisfied(self):
        task = make_task("T001", depends_on=["T002"])
        tasks = {task.id: task,
                 "T002": make_task("T002", status="cancelled")}

        blockers = dependency_blockers(task, tasks)

        self.assertEqual(
            ("depends on T002, which is cancelled and will never be "
             "done",),
            blockers,
        )

    def test_a_dependency_on_a_missing_task_blocks_and_says_so(self):
        task = make_task("T001", depends_on=["T404"])

        blockers = dependency_blockers(task, {task.id: task})

        self.assertEqual(
            ("depends on T404, which no task in the roadmap defines",),
            blockers,
        )

    def test_every_unmet_dependency_is_reported_not_just_the_first(self):
        task = make_task("T001", depends_on=["T002", "T003", "T004"])
        tasks = {
            task.id: task,
            "T002": make_task("T002", status="ready"),
            "T003": make_task("T003", status="done"),
            "T004": make_task("T004", status="blocked"),
        }

        blockers = dependency_blockers(task, tasks)

        self.assertEqual(2, len(blockers))
        self.assertTrue(blockers[0].startswith("depends on T002"))
        self.assertTrue(blockers[1].startswith("depends on T004"))

    def test_a_fully_blocked_roadmap_recommends_nothing(self):
        roadmap = make_roadmap(
            [make_task("T001", depends_on=["T404"])],
            [make_milestone("v1")],
        )

        recommendation = recommend_next(roadmap)

        self.assertIsNone(recommendation.candidate)
        self.assertEqual(1, len(recommendation.skipped))
        self.assertIn("unfinished dependencies", recommendation.reason)


class SuggestedActionTest(unittest.TestCase):

    def test_each_status_names_the_roadmap_skill_that_moves_it_on(self):
        expected = {
            "ready": "task-execute",
            "in-progress": "task-execute",
            "review": "human-review",
            "backlog": "task-prepare",
            "blocked": "task-update",
        }

        for status, action in expected.items():
            with self.subTest(status=status):
                task = make_task("T001", status=status)
                self.assertEqual(action, task.suggested_action)


class ExplanationTest(unittest.TestCase):

    def test_the_reason_names_the_milestone_position_and_score(self):
        roadmap = make_roadmap(
            [make_task("T001", ice=560), make_task("T002")],
            [make_milestone("v1", tasks=["T001", "T002"])],
        )

        reason = recommend_next(roadmap).reason

        self.assertIn("milestone v1", reason)
        self.assertIn("task 1 of 2 in the milestone list", reason)
        self.assertIn("ICE 560", reason)

    def test_the_reason_omits_a_score_the_task_does_not_have(self):
        roadmap = make_roadmap([make_task("T001")],
                               [make_milestone("v1")])

        reason = recommend_next(roadmap).reason

        self.assertNotIn("ICE", reason)


if __name__ == "__main__":
    unittest.main()
