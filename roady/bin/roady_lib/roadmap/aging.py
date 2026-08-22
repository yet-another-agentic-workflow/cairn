"""Whether a ready task's plan predates the work it is coupled to.

``ready`` is defined as "can immediately be executed". A prepared task
then waits — for a slot, for a dependency, for a maintainer — while
other work lands, and when it does the plan may still name a signature
that has changed, a mechanism that has been replaced or a document that
has been rewritten. Nothing compared the two dates, so the plan read as
current until an executor was halfway through it.

One traversal answers both halves of that. ``depends_on`` is written in
exactly one place, the dependent's own ``00-meta.yml``, so walking a
ready task's own dependencies finds the neighbour whose result landed
and the neighbour whose definition moved alike. They differ only in
which of the neighbour's files git dated last, which is why the finding
names it.

Nothing is stored, and no field is added. The store is a git repository,
so when a record was last committed is already in it — which is the
authority rather than ``updated:`` in ``00-meta.yml``, a field somebody
has to remember and the store's own history shows being dropped.

``read_aging`` is the only function here that touches git;
``records_to_read`` and ``aged_plans`` are functions of a loaded roadmap
and a mapping, so every rule is tested with no repository at all.
Failure is one case rather than three, as in ``holders.py``: no
repository, no git, and a repository with no commit yet all arrive as a
``RoadyError``, and all become the same warning beside a board that
still prints.

It reports and never blocks, and only the recorded edge is walked: a
coupling nobody wrote into ``depends_on`` is not caught, because
guessing at one is the judgement this refuses to make.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping

from ..errors import RoadyError
from ..repository import last_commit_date
from .model import Roadmap, Task, natural_key

# The neighbour's files whose date says its work has moved on: its
# result landed, or its definition or its plan was rewritten. This is
# the tie-break order too, and that is not a nicety — ``task accept``
# moves the whole directory with ``git mv``, so every file of an
# archived neighbour carries one date, and "its result landed" is the
# true thing to print about it.
WATCHED_FILES = ("50-result.md", "30-plan.md", "10-description.md")

# The file whose date is the plan's own age.
PLAN_FILE = "30-plan.md"

# The one status this reads. A plan the work has overtaken is exactly
# what makes "can immediately be executed" false while the status still
# claims it; no other status is claiming it.
READY_STATUS = "ready"

# Said once when git cannot be asked at all, so a board prints without
# the check rather than failing over something it derives.
UNAVAILABLE_WARNING = "whether a plan has aged is unavailable: {reason}"


@dataclass(frozen=True)
class Aged:
    """One ready task whose plan predates a neighbour's record.

    Which of the neighbour's files moved is carried because it is the
    whole difference between "its work landed" and "its definition
    changed", and a reader judges those two differently.
    """

    task_id: str
    plan_date: str
    neighbour_id: str
    neighbour_file: str
    neighbour_date: str

    @property
    def line(self) -> str:
        """The finding as one line, wherever it is reported.

        Three commands print this, and a second wording would drift
        from the first. Both dates in full, as git recorded them: the
        two routinely fall on one day, and a line saying a date
        predates itself reads as a bug in the tool.
        """
        return (f"{self.task_id}: plan older than {self.neighbour_id}'s "
                f"{self.neighbour_file}, {self.plan_date} < "
                f"{self.neighbour_date}")


@dataclass(frozen=True)
class Aging:
    """What has aged, and what could not be read.

    No findings and no warnings is what a board with nothing wrong
    answers, and it is what the silence this check needs is built on.
    """

    findings: tuple[Aged, ...]
    warnings: tuple[str, ...] = ()

    @property
    def task_ids(self) -> frozenset[str]:
        """The tasks with at least one aged neighbour, for the board."""
        return frozenset(finding.task_id for finding in self.findings)


def read_aging(root: Path, roadmap: Roadmap,
               task_ids: Iterable[str] = ()) -> Aging:
    """Ask git when each record was last committed, and judge the pairs.

    Args:
        root: a directory inside the working tree to ask — the
            roadmap's own root, never the repository being worked on,
            which holds none of these paths.
        roadmap: the loaded roadmap. It is the authority on what a task
            is, what it depends on, and where its directory sits.
        task_ids: the tasks to check. Empty means every task the
            roadmap holds, which is what a whole board asks for.

    Returns:
        The findings, in task then neighbour order. When git cannot be
        asked, nothing is found and the reason is in ``warnings``.
    """
    records = records_to_read(roadmap, task_ids)
    try:
        recorded = {
            record: last_commit_date(root, _record_path(roadmap, record))
            for record in records
        }
    except RoadyError as error:
        return Aging((), (UNAVAILABLE_WARNING.format(reason=error),))
    return Aging(aged_plans(roadmap, task_ids, recorded))


def records_to_read(roadmap: Roadmap,
                    task_ids: Iterable[str]) -> tuple[tuple[str, str], ...]:
    """Which records git has to be asked about, as (task id, filename).

    A task that cannot report is never asked about — one that is not
    ready, or one whose ``depends_on`` is empty — so the ordinary
    board, where most tasks are one or the other, costs no subprocess
    at all.

    Args:
        roadmap: the loaded roadmap.
        task_ids: the tasks to check; empty means all of them.

    Returns:
        Each pair once, in the order a reader would ask them: the ready
        task's own plan, then every watched file of each neighbour.
    """
    records: list[tuple[str, str]] = []
    for task in _ready(roadmap, task_ids):
        neighbours = _neighbours(roadmap, task)
        if not neighbours:
            continue
        records.append((task.id, PLAN_FILE))
        records.extend((neighbour.id, filename)
                       for neighbour in neighbours
                       for filename in WATCHED_FILES)
    # De-duplicated because two ready tasks routinely wait on one
    # neighbour, and git is asked once per record rather than per edge.
    return tuple(dict.fromkeys(records))


def aged_plans(roadmap: Roadmap, task_ids: Iterable[str],
               recorded: Mapping[tuple[str, str], str | None],
               ) -> tuple[Aged, ...]:
    """Which ready tasks' plans the work around them has overtaken.

    Args:
        roadmap: the loaded roadmap.
        task_ids: the tasks to check; empty means all of them.
        recorded: what git answered, by ``(task id, filename)``. A pair
            git holds no commit for is absent or ``None``, and here the
            two mean the same thing: nothing to compare against.

    Returns:
        One finding per aged (task, neighbour) pair, naming that
        neighbour's newest watched file. Ordered by task id, then by
        neighbour id.
    """
    findings: list[Aged] = []
    for task in _ready(roadmap, task_ids):
        plan_date = recorded.get((task.id, PLAN_FILE))
        # A plan git holds no commit for was written this session and
        # ``task ready`` has not committed it yet, so it cannot be old.
        if plan_date is None:
            continue
        for neighbour in _neighbours(roadmap, task):
            aged = _finding(task, plan_date, neighbour, recorded)
            if aged is not None:
                findings.append(aged)
    return tuple(findings)


def _finding(task: Task, plan_date: str, neighbour: Task,
             recorded: Mapping[tuple[str, str], str | None],
             ) -> Aged | None:
    """Has this neighbour moved since the plan was last committed?

    The neighbour's newest watched file decides it and is the one
    named: a finding pointing at ``50-result.md`` where the description
    moved later would send the reader to the wrong file.
    """
    moved = _newest(neighbour, recorded)
    if moved is None:
        return None
    filename, date = moved
    if _moment(date) <= _moment(plan_date):
        return None
    return Aged(task_id=task.id, plan_date=plan_date,
                neighbour_id=neighbour.id, neighbour_file=filename,
                neighbour_date=date)


def _newest(neighbour: Task,
            recorded: Mapping[tuple[str, str], str | None],
            ) -> tuple[str, str] | None:
    """The neighbour's last-moved watched file, and when it moved.

    ``max`` answers with the first of equal values, and WATCHED_FILES
    is already in the order a tie is to be broken, so an archived
    neighbour — whose files all carry the date the work was accepted —
    reports its result.
    """
    dated = [(filename, recorded[(neighbour.id, filename)])
             for filename in WATCHED_FILES
             if recorded.get((neighbour.id, filename)) is not None]
    if not dated:
        return None
    return max(dated, key=lambda moved: _moment(moved[1]))


def _ready(roadmap: Roadmap, task_ids: Iterable[str]) -> list[Task]:
    """The tasks to check, in id order; only a ``ready`` one reports.

    An id the roadmap does not define is not one of them, and an id
    asked about twice is one task rather than two findings.
    """
    wanted = tuple(task_ids) or tuple(roadmap.tasks)
    found = [roadmap.task(task_id) for task_id in wanted]
    ready = {task.id: task for task in found
             if task is not None and task.status == READY_STATUS}
    return sorted(ready.values(), key=lambda task: natural_key(task.id))


def _neighbours(roadmap: Roadmap, task: Task) -> list[Task]:
    """The tasks this one depends on, in id order.

    Only what ``depends_on`` records, and a dependency naming no task
    in the roadmap has no records to date. A neighbour's own status is
    never read: a ``backlog`` neighbour whose description was rewritten
    is precisely the case this exists for.
    """
    found = [roadmap.task(dependency_id)
             for dependency_id in task.depends_on]
    defined = {neighbour.id: neighbour for neighbour in found
               if neighbour is not None}
    return sorted(defined.values(),
                  key=lambda neighbour: natural_key(neighbour.id))


def _record_path(roadmap: Roadmap, record: tuple[str, str]) -> str:
    """One record as git addresses it from the roadmap root."""
    task_id, filename = record
    return f"{roadmap.tasks[task_id].path}/{filename}"


def _moment(recorded: str) -> datetime:
    """One committer date as a moment, so two offsets still compare.

    ``%cI`` carries the committer's own offset, and a store written
    from two timezones — or across a daylight-saving change — holds
    dates that do not sort as text.
    """
    return datetime.fromisoformat(recorded)
