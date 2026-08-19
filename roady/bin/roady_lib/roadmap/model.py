"""The roadmap data model: tasks, milestones, and the roadmap itself.

Everything here is read-only. ``00-meta.yml`` is the only place a task's
status is recorded; the directory a task sits in says nothing about it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

# Statuses a task can still be worked on, most immediately workable
# first. This is the primary lifecycle signal used for ranking.
WORKABLE_STATUSES = (
    "ready",
    "review",
    "in-progress",
    "backlog",
    "blocked",
)

# A dependency is satisfied only by this status.
FINISHED_STATUS = "done"

# Statuses that end a task's life. Tasks in these are never recommended,
# and a dependency on one can never be satisfied.
ABANDONED_STATUSES = ("cancelled", "deprecated")

# Every status past which a task says nothing about work still to come.
# What is finished and what was abandoned are different answers to
# "should I read this?" and the same answer to "is anyone in this code?"
FINAL_STATUSES = (FINISHED_STATUS, *ABANDONED_STATUSES)

# Every status in lifecycle order, as listed in schema.yml. Orders
# milestones against each other, and tasks in an overview or a status
# listing; ranking what to work on next uses WORKABLE_STATUSES.
LIFECYCLE_ORDER = (
    "review",
    "in-progress",
    "ready",
    "blocked",
    "backlog",
    "deprecated",
    "cancelled",
    "done",
)

# What moves the task on, per status. These are skill names, as
# ``roady skills list`` prints them, except ``human-review``: accepting a
# task is the maintainer's step and deliberately has no skill.
SUGGESTED_ACTIONS = {
    "ready": "task-execute",
    "in-progress": "task-execute",
    "review": "human-review",
    "backlog": "task-prepare",
    "blocked": "task-update",
}

# Sorts after every real position in a milestone's ``tasks:`` list.
_UNPLACED = 1 << 30


def natural_key(text: str) -> tuple:
    """Sort key that orders ``v2`` before ``v10``."""
    return tuple(int(part) if part.isdigit() else part
                 for part in re.split(r"(\d+)", text))


def lifecycle_rank(status: str) -> int:
    """Position in LIFECYCLE_ORDER; an unknown status sorts last."""
    try:
        return LIFECYCLE_ORDER.index(status)
    except ValueError:
        return len(LIFECYCLE_ORDER)


def position_key(position: int | None) -> int:
    """Sort key for a place in a milestone's ``tasks:`` list.

    A task the milestone does not list sorts after every listed one,
    without pretending to hold a position of its own.
    """
    return _UNPLACED if position is None else position


def score_key(score: float | None) -> tuple[int, float]:
    """Sort key putting higher scores first, missing scores last.

    A task that was never scored must not sort as if it had scored
    zero, and must not overtake one that carries a real number.
    """
    if score is None:
        return (1, 0.0)
    return (0, -score)


@dataclass(frozen=True)
class Task:
    """One task directory, as described by its ``00-meta.yml``.

    The named fields are the ones the tools reason about. ``meta`` keeps
    the whole mapping as it was written, so that a field added to a task
    reaches an overview without this class having to learn about it.
    """

    id: str
    name: str
    title: str
    status: str
    milestone: str | None
    epic: str | None
    depends_on: tuple[str, ...] = ()
    # The forward half of an edge whose reverse a principle used to
    # carry as ``derives:``. It is named here so that ``cairn adr
    # graph`` has a reader for the task end of it.
    derives_from: tuple[str, ...] = ()
    components: tuple[str, ...] = ()
    impact: float | None = None
    confidence: float | None = None
    ease: float | None = None
    ice: float | None = None
    path: str = ""
    description: str = ""
    meta: Mapping = field(default_factory=dict, compare=False,
                          repr=False)

    @property
    def is_workable(self) -> bool:
        return self.status in WORKABLE_STATUSES

    @property
    def is_finished(self) -> bool:
        return self.status == FINISHED_STATUS

    @property
    def is_final(self) -> bool:
        """Is this task's life over — done, cancelled or deprecated?"""
        return self.status in FINAL_STATUSES

    @property
    def suggested_action(self) -> str:
        return SUGGESTED_ACTIONS.get(self.status, "task-update")

    def overview_key(self) -> tuple:
        """Lifecycle order first, then the most valuable task first."""
        return (lifecycle_rank(self.status), score_key(self.ice),
                natural_key(self.id))


@dataclass(frozen=True)
class Milestone:
    """One milestone directory, as described by its ``meta.yml``."""

    id: str
    name: str
    title: str
    status: str
    tasks: tuple[str, ...] = ()
    path: str = ""

    def order_key(self) -> tuple:
        """Earlier lifecycle status first, then ``v1`` before ``v2``."""
        return (lifecycle_rank(self.status), natural_key(self.id))


@dataclass(frozen=True)
class Roadmap:
    """Every task and milestone found below one roadmap root.

    ``tasks`` is keyed by id, so an id claimed twice has one winner
    there — the first one read. The other tasks are in ``duplicates``,
    beside the dict rather than in it: re-keying the dict would reach
    dependency resolution, the milestone lists, the CSV and the ranking,
    while the defect only has to be *visible*, which is the board's job
    and the guard's.
    """

    root: Path
    tasks: dict[str, Task]
    milestones: tuple[Milestone, ...]
    warnings: tuple[str, ...] = field(default=())
    duplicates: tuple[Task, ...] = field(default=())

    def task(self, task_id: str) -> Task | None:
        """The task with this id, in any case; ``f048`` finds ``F048``.

        Answering with ``None`` rather than raising, because what an
        unknown id means is the caller's to say: ``task path`` names the
        roadmap it looked in, and ``organize`` names the sweep.
        """
        return self.tasks.get(task_id.strip().upper())

    def duplicates_of(self, task_id: str) -> tuple[Task, ...]:
        """The other tasks claiming this id, in the order they were read.

        Empty for every id claimed once, which is every id in a roadmap
        with nothing wrong with it.
        """
        wanted = task_id.strip().upper()
        return tuple(task for task in self.duplicates
                     if task.id == wanted)

    def milestone(self, milestone_id: str | None) -> Milestone | None:
        if milestone_id is None:
            return None
        for milestone in self.milestones:
            if milestone.id == milestone_id:
                return milestone
        return None

    def milestone_rank(self, milestone_id: str | None) -> int:
        """Position of a milestone in the plan; unassigned tasks last."""
        for rank, milestone in enumerate(self.milestones):
            if milestone.id == milestone_id:
                return rank
        return len(self.milestones)

    def position_in_milestone(self, task: Task) -> int | None:
        """Index in the milestone's ordered ``tasks:`` list, if listed.

        That list is where a milestone records the sequence its tasks
        run in, so every view of the board reads the order from here.
        """
        milestone = self.milestone(task.milestone)
        if milestone is None or task.id not in milestone.tasks:
            return None
        return milestone.tasks.index(task.id)
