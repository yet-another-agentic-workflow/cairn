"""Deterministic ranking of roadmap tasks.

The ranking answers one question: of the tasks that can be worked on
right now, which one does the plan put first? Signals, strongest first:

1. milestone order  - the plan decides what is worth doing at all
2. lifecycle status - ``ready`` beats ``backlog``, see WORKABLE_STATUSES
3. position in the milestone's ``tasks:`` list
4. ICE score, then impact, as tie-breakers
5. task id, so that equal tasks still rank in a stable order

Dependencies are not a ranking signal but a filter: a task whose
``depends_on`` targets are not done is skipped, with the reason kept so
the caller can explain the skip.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import (
    ABANDONED_STATUSES,
    WORKABLE_STATUSES,
    Roadmap,
    Task,
    natural_key,
    position_key,
    score_key,
)


@dataclass(frozen=True)
class Candidate:
    """A workable task, its rank inputs, and what blocks it."""

    task: Task
    milestone_rank: int
    position_in_milestone: int | None
    blockers: tuple[str, ...] = ()

    @property
    def is_executable(self) -> bool:
        return not self.blockers

    def sort_key(self) -> tuple:
        return (
            self.milestone_rank,
            _status_rank(self.task.status),
            position_key(self.position_in_milestone),
            score_key(self.task.ice),
            score_key(self.task.impact),
            natural_key(self.task.id),
        )


@dataclass(frozen=True)
class Recommendation:
    """The task to work on next, and the ones passed over to reach it."""

    candidate: Candidate | None
    skipped: tuple[Candidate, ...] = ()
    reason: str = ""


def _status_rank(status: str) -> int:
    try:
        return WORKABLE_STATUSES.index(status)
    except ValueError:
        return len(WORKABLE_STATUSES)


def dependency_blockers(task: Task,
                        tasks: dict[str, Task]) -> tuple[str, ...]:
    """Why ``task`` cannot start yet, one sentence per dependency."""
    blockers = []
    for dependency_id in task.depends_on:
        dependency = tasks.get(dependency_id)
        if dependency is None:
            blockers.append(
                f"depends on {dependency_id}, which no task in the "
                f"roadmap defines"
            )
        elif dependency.is_finished:
            continue
        elif dependency.status in ABANDONED_STATUSES:
            blockers.append(
                f"depends on {dependency_id}, which is "
                f"{dependency.status} and will never be done"
            )
        else:
            blockers.append(
                f"depends on {dependency_id} ({dependency.status}), "
                f"which is not done"
            )
    return tuple(blockers)


def rank_tasks(roadmap: Roadmap) -> list[Candidate]:
    """Every workable task, most valuable to work on next first."""
    candidates = [_build_candidate(task, roadmap)
                  for task in roadmap.tasks.values()
                  if task.is_workable]
    return sorted(candidates, key=Candidate.sort_key)


def _build_candidate(task: Task, roadmap: Roadmap) -> Candidate:
    return Candidate(
        task=task,
        milestone_rank=roadmap.milestone_rank(task.milestone),
        position_in_milestone=roadmap.position_in_milestone(task),
        blockers=dependency_blockers(task, roadmap.tasks),
    )


def recommend_next(roadmap: Roadmap) -> Recommendation:
    """Pick the highest ranked task that nothing is blocking.

    Tasks ranked above it are returned as ``skipped``, each carrying the
    dependency that pushed it out of the way.
    """
    skipped = []
    for candidate in rank_tasks(roadmap):
        if candidate.is_executable:
            return Recommendation(candidate, tuple(skipped),
                                  explain(candidate, roadmap))
        skipped.append(candidate)

    return Recommendation(None, tuple(skipped),
                          _explain_nothing(tuple(skipped)))


def explain(candidate: Candidate, roadmap: Roadmap) -> str:
    """One sentence saying why this task ranked first."""
    task = candidate.task
    milestone = roadmap.milestone(task.milestone)
    where = (f"in milestone {milestone.id} ({milestone.title})"
             if milestone else "with no milestone")
    details = _rank_details(candidate, milestone)
    suffix = f" [{', '.join(details)}]" if details else ""
    return (f"Highest ranked {task.status} task {where}, with every "
            f"dependency satisfied.{suffix}")


def _rank_details(candidate: Candidate, milestone) -> list[str]:
    details = []
    if candidate.position_in_milestone is not None and milestone:
        details.append(
            f"task {candidate.position_in_milestone + 1} of "
            f"{len(milestone.tasks)} in the milestone list"
        )
    if candidate.task.ice is not None:
        details.append(f"ICE {candidate.task.ice:g}")
    return details


def _explain_nothing(skipped: tuple[Candidate, ...]) -> str:
    if not skipped:
        return ("No workable task exists: every task is done, cancelled "
                "or deprecated.")
    return (f"All {len(skipped)} workable tasks are waiting on "
            f"unfinished dependencies.")
