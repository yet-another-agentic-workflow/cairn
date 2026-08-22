"""The whole board as one line per task, built to be grepped.

Each line is ``<milestone> <task id> <status> <holder> <title>``, so
that ``cairn roadmap status | grep ' ready '`` answers "what is ready?"
and ``| grep '^v1 '`` answers "what is in v1?". Nothing else is printed
to stdout, so every line of the output is a task.

The holder says who is working on the task and on which branch. It is
handed in rather than read here, because this module reads the
``Roadmap`` and its arguments and nothing else; git is asked in
``holders.py``, one call for the whole board. The aged ids arrive the
same way, from ``aging.py``.

Asking for details adds two columns before the title: the components the
task touches, and the tasks it depends on. A dependency the plan does not
reach before the task that needs it is marked, because the plan would
then start the task while a prerequisite is still open. That is judged
against the plan order in ``ordering.py`` and not against the order asked
for here, so the marks say the same thing in every view.

A ready task whose plan the work around it has overtaken is marked on
the id too. Which of the three things a mark means is not in the glyph
— the module has one, deliberately — and a reader who cannot tell asks
`roady task path <ID>`, which says it in words.

An id claimed by two task directories gets a **line each**, marked, the
second directly after the first. A summary line would break the contract
above, and it would leave the second task off the board — which is the
harm a dropped duplicate did in the first place.

What sequence the lines come in is decided in ``ordering.py``; this
module only renders the sequence it is handed, and it is the only place
that knows a duplicate exists — nothing that orders or ranks sees one.
"""

from __future__ import annotations

from typing import Collection, Mapping, Sequence

from .model import ABANDONED_STATUSES, Roadmap, Task
from .ordering import plan_order

# Stands in for the milestone of a task the plan has not placed yet. A
# dash keeps the column filled, so the line still has five fields.
UNASSIGNED_MILESTONE = "-"

# Same reason, for a holder or detail column the task says nothing
# about.
EMPTY_CELL = "-"

COLUMN_SEPARATOR = "  "

# Separates the values inside one detail cell. No spaces, so the columns
# stay countable with `awk`.
VALUE_SEPARATOR = ","

# Marks a dependency the plan reaches only after the task waiting for it.
# It sits on the id rather than on the line, so a task with several
# dependencies still says which one is out of order.
OUT_OF_ORDER_MARKER = "⚠"

# Marks both sides of an id two task directories claim. The same glyph:
# both say "this line needs attention", and a second symbol would be one
# more thing to learn. It sits in front of the id, so `grep F073` still
# matches — and marking both sides rather than the loser alone keeps
# either line readable on its own.
DUPLICATE_MARKER = OUT_OF_ORDER_MARKER

# Marks a ready task whose plan predates work it depends on. The same
# glyph again, for the same reason, and named separately because the
# meaning is its own: `grep '⚠'` answers "what needs a look?" and the
# reference page is where the three meanings are told apart.
AGED_MARKER = OUT_OF_ORDER_MARKER


def status_lines(roadmap: Roadmap, tasks: Sequence[Task],
                 details: bool = False,
                 holders: Mapping[str, Sequence[str]] | None = None,
                 aged: Collection[str] = (),
                 ) -> list[str]:
    """Render ``tasks`` as one line each, in the order given.

    Args:
        roadmap: the roadmap the tasks come from, read for the plan
            order, for what a dependency id points at, and for the
            duplicates the order it was handed cannot carry.
        tasks: the tasks to list, already in the order to print them.
        details: also list each task's components and dependencies.
        holders: who holds each task, by task id, as ``holders.py``
            derives it. A task absent from it is held by nobody, and so
            is every task when nothing is passed.
        aged: the ids whose plan predates work they depend on, as
            ``aging.py`` derives it. Nothing passed marks nothing.

    Returns:
        One line per task, columns padded to align. A task whose id is
        claimed twice is followed immediately by the other claimant, and
        both ids are marked.
    """
    planned = _plan_places(roadmap)
    held = holders or {}
    rows = [_row(task, roadmap, planned, details, held, aged)
            for task in _with_duplicates(roadmap, tasks)]
    return [_render(row, _column_widths(rows)) for row in rows]


def _with_duplicates(roadmap: Roadmap,
                     tasks: Sequence[Task]) -> list[Task]:
    """The tasks to render: each one, then anything sharing its id."""
    listed = []
    for task in tasks:
        listed.append(task)
        listed.extend(roadmap.duplicates_of(task.id))
    return listed


def _plan_places(roadmap: Roadmap) -> dict[str, int]:
    """Where the plan puts each task, by id."""
    return {task.id: place
            for place, task in enumerate(plan_order(roadmap))}


def _row(task: Task, roadmap: Roadmap, planned: dict[str, int],
         details: bool, holders: Mapping[str, Sequence[str]],
         aged: Collection[str]) -> tuple[str, ...]:
    """One task's cells, the title last so it needs no padding."""
    columns = (task.milestone or UNASSIGNED_MILESTONE,
               _task_id(task, roadmap, aged), task.status,
               _holders(task, holders))
    if details:
        columns += (_components(task),
                    _dependencies(task, roadmap, planned))
    return columns + (task.title,)


def _task_id(task: Task, roadmap: Roadmap,
             aged: Collection[str]) -> str:
    """The id, marked when a directory claims it twice or its plan aged.

    One mark, never two: the glyph is the same and a doubled one would
    read as a second, worse kind of problem.
    """
    if roadmap.duplicates_of(task.id):
        return f"{DUPLICATE_MARKER}{task.id}"
    if task.id in aged:
        return f"{AGED_MARKER}{task.id}"
    return task.id


def _holders(task: Task, holders: Mapping[str, Sequence[str]]) -> str:
    """Who is working on this task, or ``-`` when nobody is.

    Looked up by id, so both sides of a duplicate answer the same: a
    holder is derived from a branch name, and a branch names an id
    rather than a directory.
    """
    return VALUE_SEPARATOR.join(holders.get(task.id, ())) or EMPTY_CELL


def _components(task: Task) -> str:
    return VALUE_SEPARATOR.join(task.components) or EMPTY_CELL


def _dependencies(task: Task, roadmap: Roadmap,
                  planned: dict[str, int]) -> str:
    """The tasks this one waits for, marking the ones planned too late."""
    marked = [_dependency(dependency_id, task, roadmap, planned)
              for dependency_id in task.depends_on]
    return VALUE_SEPARATOR.join(marked) or EMPTY_CELL


def _dependency(dependency_id: str, task: Task, roadmap: Roadmap,
                planned: dict[str, int]) -> str:
    if _is_reached_too_late(dependency_id, task, roadmap, planned):
        return f"{OUT_OF_ORDER_MARKER}{dependency_id}"
    return dependency_id


def _is_reached_too_late(dependency_id: str, task: Task,
                         roadmap: Roadmap,
                         planned: dict[str, int]) -> bool:
    """Would the plan start ``task`` before this dependency is done?

    A finished dependency is satisfied wherever it is planned. One the
    roadmap does not define, or one that ended in ``cancelled`` or
    ``deprecated``, can never be done, so no order of work saves it.
    Everything else is a question of place: a dependency the plan puts
    after the task that needs it is worked on after it too.
    """
    dependency = roadmap.tasks.get(dependency_id)
    if dependency is None:
        return True
    if dependency.is_finished:
        return False
    if dependency.status in ABANDONED_STATUSES:
        return True
    return planned[dependency_id] > planned[task.id]


def _column_widths(rows: list[tuple[str, ...]]) -> tuple[int, ...]:
    """Width of every column but the title, which needs none."""
    columns = max((len(row) for row in rows), default=1) - 1
    return tuple(max((len(row[column]) for row in rows), default=0)
                 for column in range(columns))


def _render(row: tuple[str, ...], widths: tuple[int, ...]) -> str:
    padded = [cell.ljust(width) for cell, width in zip(row, widths)]
    return COLUMN_SEPARATOR.join([*padded, row[-1]]).rstrip()
