"""Which tier a task belongs in, and how it gets there.

The task directory has three tiers (``doc/roadmap/00-RULES.md``): the
working set at the top, ``backlog/`` for what has not started, and
``archive/`` for what is finished. A tier is not a status — four of the
eight statuses share the working set — it is a function of one:

    tier_for_status(status) -> "" | "backlog" | "archive"

Every property the tiers need falls out of that one function. The sweep
is "every task whose directory is not the tier its status implies", the
guard is the same question reported instead of repaired, and accepting a
task needs no rule of its own.

``tier_for_status``, ``tier_of`` and ``misplaced`` are pure: a status or
a loaded roadmap in, data out, so the table is tested without a git
repository. Only ``organize`` touches disk, and it delegates the rename
to ``repository.move_tracked``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Sequence

from ..repository import move_tracked
from ..roadmap.model import Roadmap, Task, natural_key
from .errors import TaskError

# The working set has no directory of its own: it *is* the top level,
# which is what an editor and an agent should see first.
WORKING_SET_TIER = ""
BACKLOG_TIER = "backlog"
ARCHIVE_TIER = "archive"

# The tiers that add a path segment. Both are flat — which milestone held
# what is a ``roadmap status`` query, not a directory shape.
NESTED_TIERS = (BACKLOG_TIER, ARCHIVE_TIER)

# The directory the tiers sit in, relative to the roadmap root.
TASKS_DIRECTORY = "tasks"

_TIER_BY_STATUS = {
    "backlog": BACKLOG_TIER,
    "done": ARCHIVE_TIER,
    "deprecated": ARCHIVE_TIER,
    "cancelled": ARCHIVE_TIER,
}


@dataclass(frozen=True)
class Misplacement:
    """One task whose directory and status disagree.

    ``source`` and ``destination`` are relative to the roadmap root, as
    ``Task.path`` is, so a misplacement carries no knowledge of where
    the roadmap itself sits.
    """

    task_id: str
    status: str
    source: str
    destination: str


def tier_for_status(status: str) -> str:
    """The tier a task in this status belongs in.

    Args:
        status: a status as ``schema.yml`` defines it.

    Returns:
        ``"backlog"``, ``"archive"``, or ``""`` for the working set. An
        unknown status keeps the task in the working set, where it stays
        visible; reporting it as unknown is the loader's job.
    """
    return _TIER_BY_STATUS.get(status, WORKING_SET_TIER)


def tier_of(task: Task) -> str:
    """The tier the task's directory currently sits in.

    Args:
        task: a loaded task, whose ``path`` is relative to the roadmap
            root — ``tasks/archive/F048-slug`` or ``tasks/F059-slug``.

    Returns:
        Whatever sits between ``tasks/`` and the task's own directory: a
        tier name, or ``""`` for the working set. A task nested anywhere
        else answers with that path, so it is reported rather than
        mistaken for a tier it resembles.
    """
    directory = PurePosixPath(task.path).parent
    tier = directory.relative_to(TASKS_DIRECTORY).as_posix()
    return WORKING_SET_TIER if tier == "." else tier


def misplaced(roadmap: Roadmap,
              task_ids: Sequence[str] = ()) -> tuple[Misplacement, ...]:
    """Every task whose location disagrees with its status.

    Args:
        roadmap: the loaded roadmap to question.
        task_ids: the ids to limit the question to, in any case; every
            task when empty.

    Returns:
        One misplacement per task that is out of place, ordered by id. A
        task already in its tier produces nothing.

    Raises:
        TaskError: an id was named that this roadmap does not carry.
    """
    found = (_misplacement(task) for task in _selected(roadmap, task_ids))
    return tuple(finding for finding in found if finding is not None)


def organize(roadmap: Roadmap,
             task_ids: Sequence[str] = ()) -> tuple[Misplacement, ...]:
    """Move every out-of-place task into the tier its status implies.

    The move is staged, so it shows as a rename before the commit rather
    than after, and the status change that caused it can ride the same
    commit. No precondition on the working tree, for the same reason:
    this runs on top of an uncommitted status edit.

    Args:
        roadmap: the loaded roadmap to sweep. It has to sit in a git
            working tree, because a move is a ``git mv``.
        task_ids: the ids to limit the sweep to; every task when empty.

    Returns:
        What was moved, in the order it was moved. Empty when every task
        is already in place, which is what makes this idempotent.

    Raises:
        TaskError: an id was named that this roadmap does not carry.
        RoadyError: the roadmap is not in a git working tree, or git
            refused a move.
    """
    moved = []
    for finding in misplaced(roadmap, task_ids):
        destination = roadmap.root / finding.destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        move_tracked(roadmap.root, roadmap.root / finding.source,
                     destination)
        moved.append(finding)
    return tuple(moved)


def _selected(roadmap: Roadmap,
              task_ids: Sequence[str]) -> tuple[Task, ...]:
    """The tasks the caller asked about, ordered by id."""
    if task_ids:
        tasks = tuple(_task(roadmap, task_id) for task_id in task_ids)
    else:
        tasks = tuple(roadmap.tasks.values())
    return tuple(sorted(tasks, key=lambda task: natural_key(task.id)))


def _task(roadmap: Roadmap, task_id: str) -> Task:
    task = roadmap.task(task_id)
    if task is None:
        raise TaskError(f"no task with id '{task_id}' in the roadmap")
    return task


def _misplacement(task: Task) -> Misplacement | None:
    wanted = tier_for_status(task.status)
    if tier_of(task) == wanted:
        return None
    destination = PurePosixPath(TASKS_DIRECTORY, wanted, task.name)
    return Misplacement(
        task_id=task.id,
        status=task.status,
        source=task.path,
        destination=destination.as_posix(),
    )
