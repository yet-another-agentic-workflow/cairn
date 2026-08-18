"""Which tasks came out of one record. Nothing here writes.

Only the forward half of an edge is ever written down. A principle names
no task; the task carries ``derives_from: [P00N]`` in its ``00-meta.yml``,
so "what came out of this record" is a question about the work records
and is answered here, from the same direction.

It lives in roady because the field is a task's. The tool that holds the
decisions asks for the answer over the command line rather than reading
the store itself — the two ship separately, and a project may adopt
either one alone.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import Roadmap, Task, natural_key


@dataclass(frozen=True)
class TaskLink:
    """One task whose ``derives_from`` names a record."""

    id: str
    status: str
    title: str


def deriving_tasks(roadmap: Roadmap, record_id: str) -> tuple[TaskLink,
                                                              ...]:
    """The tasks whose ``derives_from`` names this record.

    Args:
        roadmap: a loaded roadmap. Loading one costs every task's
            metadata, which is why this is a command of its own rather
            than something every query pays for.
        record_id: the record to look for, in any case.

    Returns:
        One link per task, ordered by id, duplicates included — a task
        claiming an id twice is a roadmap finding rather than something
        to hide here.
    """
    wanted = record_id.strip().upper()
    found = [task for task in _every_task(roadmap)
             if wanted in {name.strip().upper()
                           for name in task.derives_from}]
    ordered = sorted(found, key=lambda task: natural_key(task.id))
    return tuple(TaskLink(id=task.id, status=task.status,
                          title=task.title) for task in ordered)


def _every_task(roadmap: Roadmap) -> tuple[Task, ...]:
    """Every task on the board, the ones with a taken id included."""
    return (*roadmap.tasks.values(), *roadmap.duplicates)
