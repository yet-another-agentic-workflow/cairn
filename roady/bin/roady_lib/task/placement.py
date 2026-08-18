"""Placing a task: the milestone it is in, and where in its order.

A task's milestone is one line in its ``00-meta.yml``; its position is
one line in that milestone's ``tasks:`` list. Editing one by hand leaves
the other behind, and the ordering question — *where in the sequence?* —
is the half most easily skipped, although it is the half that outranks
every score (``schema.yml``). So both are one operation, and a milestone
without a position is refused rather than appended.

The split is the one ``accept.py`` established, with one difference that
matters. ``refusals`` is a function of the loaded roadmap; ``plan``
reads the two or three files and returns the text each one is to hold;
``perform`` is the only writer, and it writes what ``plan`` decided.
Composing the texts before writing any of them is what makes an anchor
the list does not carry a refusal rather than a half-finished move — the
list edits are pure, so they can fail before anything is on disk.

``perform`` still writes in the order the plan settled: the old list,
the new list, then the field. Both intermediate states are findings
:func:`disagreements` reports, so a write interrupted part-way leaves a
tree the commit hook refuses rather than one that looks correct.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from ..roadmap.loading import MILESTONE_META_FILE, TASK_META_FILE
from ..roadmap.model import Milestone, Roadmap, Task, natural_key
from .fields import EMPTY, text_with_field
from .milestone_list import Position, insert, remove
from .refusal import Refusal

# The field a task's milestone lives in.
MILESTONE_FIELD = "milestone"

# What ``--milestone`` takes to clear the field. A milestone id of the
# same spelling is not a case this roadmap has: ids are ``v0`` upwards.
UNPLACED = "none"

# The flags that answer "where in the order?". Named in the refusal,
# because the whole point of this command is that the question is not
# skippable.
POSITION_FLAGS = ("--after <ID>", "--before <ID>", "--first", "--last")


@dataclass(frozen=True)
class Write:
    """One file, and the text it is to hold after this."""

    path: Path
    text: str
    summary: str


@dataclass(frozen=True)
class Placement:
    """Where a task ends up, decided before anything is written.

    ``notes`` carries what a reader would otherwise miss: a list that
    did not carry the id has nothing to remove, and silence there reads
    as a command that did nothing.
    """

    task_id: str
    previous_milestone: str
    milestone: str
    position: Position | None
    writes: tuple[Write, ...]
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Disagreement:
    """One place where a task and a milestone contradict each other.

    The reason is built here rather than in the reporting, because the
    three shapes it has are three different facts, and each of them is
    a rule this module owns.
    """

    task_id: str
    reason: str


def refusals(roadmap: Roadmap, task: Task, milestone: str | None,
             position: Position | None) -> tuple[Refusal, ...]:
    """Every reason this task cannot be placed, not just the first.

    Answered before anything is read or written, which is what makes
    "a refusal leaves the repository as it found it" a property of the
    order rather than of a rollback.

    Args:
        roadmap: the loaded roadmap, for the milestones that exist.
        task: the task the id resolved to.
        milestone: the ``--milestone`` value as it was typed, or None
            when the flag was not given. :data:`UNPLACED` clears it.
        position: where in the order, or None when no flag was given.

    Returns:
        The refusals that apply, in the order they are checked. Empty
        means the placement can be made.
    """
    found = []
    if _is_unplacing(milestone):
        if position is not None:
            found.append(Refusal(
                f"--milestone {UNPLACED} takes {task.id} out of every "
                f"order, so there is no position to give it"))
        return tuple(found)
    if position is None:
        found.append(Refusal(
            "no position given; a milestone without a place in its "
            "order is half the decision, and the half that outranks "
            "every score", POSITION_FLAGS))
    elif position.anchor == task.id:
        found.append(Refusal(
            f"{task.id} cannot be placed relative to itself"))
    found.extend(_refuse_an_unplaceable_milestone(roadmap, task,
                                                  milestone))
    return tuple(found)


def plan(roadmap: Roadmap, task: Task, milestone: str | None,
         position: Position | None) -> Placement:
    """What placing this task writes, and where. Nothing is written.

    Args:
        roadmap: the loaded roadmap the files sit in.
        task: a task :func:`refusals` had nothing to say about.
        milestone: the ``--milestone`` value, or None to keep the one
            the task already names.
        position: where in the order, or None when the placement only
            clears the field.

    Returns:
        The files to write, in the order they are to be written: the
        list it leaves, the list it joins, then the field. The field
        goes last so that a write interrupted part-way leaves a task
        and a milestone disagreeing — which is a finding — rather than
        a task naming a milestone correctly while no list carries it,
        which nothing would report.

    Raises:
        TaskError: a file is not shaped like one this can edit, or the
            anchor is not in the list the task is going into.
        OSError: one of the files could not be read.
    """
    previous_id = task.milestone or EMPTY
    target_id = _target(task, milestone)
    previous = roadmap.milestone(previous_id)
    writes = _list_writes(roadmap, task, previous, target_id, position)
    if target_id != previous_id:
        writes = writes + (_field_write(roadmap, task, target_id),)
    return Placement(
        task_id=task.id,
        previous_milestone=previous_id,
        milestone=target_id,
        position=position,
        writes=writes,
        notes=_missing_from(previous, task),
    )


def perform(placement: Placement) -> None:
    """Write every file the plan decided, in the order it decided.

    Args:
        placement: what :func:`plan` returned.

    Raises:
        OSError: a file could not be written. Nothing rolls back: the
            state that leaves is one :func:`disagreements` reports, and
            code running after something already went wrong is code
            nobody has run.
    """
    for write in placement.writes:
        write.path.write_text(write.text, encoding="utf-8")


def disagreements(roadmap: Roadmap) -> tuple[Disagreement, ...]:
    """Every task and milestone that contradict each other, by id.

    Both directions, because either file can be the one left behind: a
    task naming a milestone that does not list it, and a milestone
    listing a task that names another, or none, or no task at all.

    One defect can show as two findings — a task moved in its own file
    alone is missing from one list and still in another — and that is
    two files to repair, so it is two lines.

    Args:
        roadmap: the loaded roadmap to question.

    Returns:
        One finding per contradiction, ordered by task id. An id two
        directories claim is not this check's finding: the tasks that
        lost the id are reported by the duplicate rule instead.
    """
    found = list(_tasks_no_milestone_lists(roadmap))
    found.extend(_listed_tasks_that_name_another(roadmap))
    return tuple(sorted(found,
                        key=lambda finding: natural_key(finding.task_id)))


def _is_unplacing(milestone: str | None) -> bool:
    """Does this ``--milestone`` value take the task out of the plan?"""
    return milestone is not None and milestone.strip() == UNPLACED


def _target(task: Task, milestone: str | None) -> str:
    """The milestone the task ends up in, empty when that is none.

    An absent flag keeps the one the task already names: reordering is
    the same decision as placing, and re-typing the milestone to make
    it invites a typo that moves a task silently.
    """
    if _is_unplacing(milestone):
        return EMPTY
    if milestone is None:
        return task.milestone or EMPTY
    return milestone.strip()


def _refuse_an_unplaceable_milestone(roadmap: Roadmap, task: Task,
                                     milestone: str | None
                                     ) -> tuple[Refusal, ...]:
    """The milestone has to exist, and there has to be one."""
    target_id = _target(task, milestone)
    if not target_id:
        return (Refusal(
            f"{task.id} would be in no milestone, so there is no order "
            f"to place it in; name one with --milestone, or "
            f"--milestone {UNPLACED} to take it out of the plan"),)
    if roadmap.milestone(target_id) is None:
        known = ", ".join(found.id for found in roadmap.milestones)
        return (Refusal(
            f"no milestone with id '{target_id}'; this roadmap has "
            f"{known}, and place never creates one"),)
    return ()


def _list_writes(roadmap: Roadmap, task: Task,
                 previous: Milestone | None, target_id: str,
                 position: Position | None) -> tuple[Write, ...]:
    """The ``tasks:`` lists to rewrite, the one it leaves first.

    A task staying in its milestone leaves no list, so a reorder is one
    file edited twice rather than a case of its own.
    """
    writes = []
    removal = _removal(roadmap, task, previous, target_id)
    if removal is not None:
        writes.append(removal)
    if target_id:
        writes.append(_insertion(roadmap, task, target_id, position))
    return tuple(writes)


def _removal(roadmap: Roadmap, task: Task, previous: Milestone | None,
             target_id: str) -> Write | None:
    """Take the id out of the list it is leaving, when it is in one."""
    if previous is None or previous.id == target_id:
        return None
    if task.id not in previous.tasks:
        return None
    path = _milestone_path(roadmap, previous)
    text = path.read_text(encoding="utf-8")
    return Write(path, remove(text, task.id), f"{task.id} removed")


def _insertion(roadmap: Roadmap, task: Task, target_id: str,
               position: Position) -> Write:
    """Put the id where the position names, in the list it joins.

    Taken out of that list first. A list already carrying the id would
    otherwise refuse the insert, and that is exactly the state this
    command repairs — a reorder, or a milestone listing a task whose
    own file had moved on. The position asked for is the one that wins.
    """
    milestone = roadmap.milestone(target_id)
    path = _milestone_path(roadmap, milestone)
    text = path.read_text(encoding="utf-8")
    without = remove(text, task.id)
    placed = insert(without, task.id, position)
    return Write(path, placed, f"{task.id} {position.description}")


def _field_write(roadmap: Roadmap, task: Task, target_id: str) -> Write:
    """The one line in the task's own file that names its milestone."""
    path = roadmap.root / task.path / TASK_META_FILE
    text = text_with_field(path, MILESTONE_FIELD, target_id)
    named = target_id if target_id else "cleared"
    return Write(path, text, f"{MILESTONE_FIELD}: {named}")


def _missing_from(milestone: Milestone | None,
                  task: Task) -> tuple[str, ...]:
    """Say when the list the task was in never carried it.

    Silence where a confirmation was expected reads as a command that
    did nothing, and this is the state the check exists to find.
    """
    if milestone is None or task.id in milestone.tasks:
        return ()
    return (f"{milestone.id} did not list {task.id}",)


def _milestone_path(roadmap: Roadmap, milestone: Milestone) -> Path:
    return roadmap.root / milestone.path / MILESTONE_META_FILE


def _tasks_no_milestone_lists(
        roadmap: Roadmap) -> Iterator[Disagreement]:
    """Every task whose own milestone does not carry its id."""
    for task in roadmap.tasks.values():
        if task.milestone is None:
            continue
        milestone = roadmap.milestone(task.milestone)
        if milestone is None:
            yield Disagreement(
                task.id,
                f"names {task.milestone}; no milestone has that id")
        elif task.id not in milestone.tasks:
            yield Disagreement(
                task.id,
                f"names {milestone.id}; {milestone.id} does not list it")


def _listed_tasks_that_name_another(
        roadmap: Roadmap) -> Iterator[Disagreement]:
    """Every id in a ``tasks:`` list whose task names something else."""
    for milestone in roadmap.milestones:
        for listed in milestone.tasks:
            task = roadmap.task(listed)
            if task is None:
                yield Disagreement(
                    listed, f"{milestone.id} lists it; no task has that "
                            f"id")
            elif task.milestone is None:
                yield Disagreement(
                    task.id,
                    f"{milestone.id} lists it; the task names none")
            elif task.milestone != milestone.id:
                yield Disagreement(
                    task.id, f"{milestone.id} lists it; the task names "
                             f"{task.milestone}")
