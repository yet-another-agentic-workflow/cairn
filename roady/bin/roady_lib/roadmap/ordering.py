"""The order tasks are listed in, and the plan order behind it.

A listing order is a list of sort keys, strongest first, as written on
the command line: ``milestone,status``. Whatever is asked for, the order
ends with milestone, the milestone's own ``tasks:`` sequence, and the
task id, so two tasks are never left in an arbitrary order and the
default spells out the order the tools have always listed.

``dependencies`` is the one key that is not a comparison. It rearranges
the order the other keys produced so that no task is listed before one it
depends on, keeping tasks in that order wherever the dependencies leave a
choice. Only a cycle can defeat it, and then the tasks it could not place
keep the order the other keys gave.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass

from .model import (
    Roadmap,
    Task,
    lifecycle_rank,
    natural_key,
    position_key,
    score_key,
)

# What each sort key compares. A key reads one task; ties fall through to
# the next key, so every value here has to be comparable against itself.
_KEY_VALUES = {
    "milestone": lambda task, roadmap:
        roadmap.milestone_rank(task.milestone),
    "status": lambda task, roadmap: lifecycle_rank(task.status),
    "position": lambda task, roadmap:
        position_key(roadmap.position_in_milestone(task)),
    "ice": lambda task, roadmap: score_key(task.ice),
    "epic": lambda task, roadmap: _text_key(task.epic),
    "components": lambda task, roadmap:
        _text_key(",".join(task.components)),
    "id": lambda task, roadmap: natural_key(task.id),
}

SORT_KEYS = tuple(_KEY_VALUES)

# Not a comparison but a rearrangement, applied after the others.
DEPENDENCIES_KEY = "dependencies"

# The order the plan works through the board, and what `status` lists
# when no order is asked for.
DEFAULT_SORT = ("milestone", "status")

# Appended to every sort, so that a listing is never arbitrary: the plan
# decides what a sort key left open, and the id decides the rest.
IMPLICIT_KEYS = ("milestone", "position", "id")


@dataclass(frozen=True)
class Order:
    """Tasks in the order that was asked for, and what defeated it."""

    tasks: tuple[Task, ...]
    warnings: tuple[str, ...] = ()


def parse_sort(specification: str) -> tuple[str, ...]:
    """Read a ``--sort`` specification like ``milestone,status``.

    Args:
        specification: comma-separated sort keys, strongest first.

    Returns:
        The keys, as written.

    Raises:
        ValueError: no key was given, or one is not a known key.
    """
    keys = tuple(part.strip() for part in specification.split(",")
                 if part.strip())
    if not keys:
        raise ValueError("no sort key given")
    known = (*SORT_KEYS, DEPENDENCIES_KEY)
    for key in keys:
        if key not in known:
            raise ValueError(f"unknown sort key '{key}'; known keys are "
                             f"{', '.join(known)}")
    return keys


def order_tasks(roadmap: Roadmap,
                keys: tuple[str, ...] = DEFAULT_SORT) -> Order:
    """Every task of the roadmap, in the order ``keys`` asks for.

    Args:
        roadmap: the roadmap to order.
        keys: sort keys, strongest first, as ``parse_sort`` returns them.

    Returns:
        The ordered tasks, plus a warning for anything the order could
        not honour. An unknown key never reaches here; ``parse_sort``
        rejects it.
    """
    base = _sorted_by_keys(roadmap, _comparison_keys(keys))
    if DEPENDENCIES_KEY not in keys:
        return Order(tuple(base))
    return _after_their_dependencies(base, roadmap)


def plan_order(roadmap: Roadmap) -> tuple[Task, ...]:
    """The sequence the plan works through, whatever a view sorts by.

    This is what an out-of-order dependency is judged against: where the
    plan puts a task is a property of the roadmap, so it does not change
    because someone chose to look at the board by ICE or by epic.
    """
    return order_tasks(roadmap, DEFAULT_SORT).tasks


def _comparison_keys(keys: tuple[str, ...]) -> tuple[str, ...]:
    """The keys that compare, with the implicit tie-breakers behind."""
    chosen = [key for key in keys if key != DEPENDENCIES_KEY]
    return tuple(chosen + [key for key in IMPLICIT_KEYS
                           if key not in chosen])


def _sorted_by_keys(roadmap: Roadmap,
                    keys: tuple[str, ...]) -> list[Task]:
    def sort_key(task: Task) -> tuple:
        return tuple(_KEY_VALUES[key](task, roadmap) for key in keys)
    return sorted(roadmap.tasks.values(), key=sort_key)


def _text_key(value: str | None) -> tuple[int, str]:
    """Sort key putting a named value first and an absent one last."""
    return (0, value) if value else (1, "")


def _after_their_dependencies(base: list[Task],
                              roadmap: Roadmap) -> Order:
    """Reorder ``base`` so nothing precedes a task it depends on.

    Tasks whose dependencies are all placed are taken in the order
    ``base`` gave, so the plan still decides between two tasks that are
    equally free to run.
    """
    place = {task.id: index for index, task in enumerate(base)}
    waiting_for = {task.id: _prerequisites(task, roadmap)
                   for task in base}
    dependents = _dependents(waiting_for)

    free = [place[task_id] for task_id, prerequisites
            in waiting_for.items() if not prerequisites]
    heapq.heapify(free)
    ordered = []
    while free:
        task = base[heapq.heappop(free)]
        ordered.append(task)
        for dependent_id in dependents[task.id]:
            waiting_for[dependent_id].discard(task.id)
            if not waiting_for[dependent_id]:
                heapq.heappush(free, place[dependent_id])

    if len(ordered) == len(base):
        return Order(tuple(ordered))
    return _fall_back_on_a_cycle(base, ordered)


def _prerequisites(task: Task, roadmap: Roadmap) -> set[str]:
    """The dependencies that can be ordered: the ones that exist.

    A ``depends_on`` naming no task cannot be placed before anything, so
    it constrains nothing here. The listing marks it instead.
    """
    return {dependency_id for dependency_id in task.depends_on
            if dependency_id in roadmap.tasks}


def _dependents(waiting_for: dict[str, set[str]]) -> dict[str, set[str]]:
    """The graph read backwards: who is waiting for each task."""
    dependents: dict[str, set[str]] = {
        task_id: set() for task_id in waiting_for}
    for task_id, prerequisites in waiting_for.items():
        for prerequisite_id in prerequisites:
            dependents[prerequisite_id].add(task_id)
    return dependents


def _fall_back_on_a_cycle(base: list[Task],
                          ordered: list[Task]) -> Order:
    """Place what a cycle allows, and say what it did not.

    Everything left is either inside a cycle or waiting behind one, so
    no dependency order exists for it. Dropping those tasks would hide
    them, so they follow in the order the other keys gave.
    """
    placed = {task.id for task in ordered}
    stuck = [task for task in base if task.id not in placed]
    return Order(
        tuple(ordered) + tuple(stuck),
        (f"cannot order {', '.join(task.id for task in stuck)} by "
         f"dependency: they are in or behind a dependency cycle, and "
         f"keep the order the other sort keys gave",),
    )
