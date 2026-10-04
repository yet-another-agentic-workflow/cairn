"""Moving a task to its next status, and committing that in the store.

Every skill but `task-review`, which writes nothing, ends in one, and
`task-execute` begins in one too.
`task-create` leaves a task written down, `task-prepare` leaves it
ready, `task-execute` starts it and leaves it in review, and the
maintainer accepts it. All are the same three steps — the status in
``00-meta.yml``, the directory into the tier that status implies, and
both committed in the store — so they are one function with the status
varying, rather than several skills each remembering the order.

**Starting is the one with a precondition, and it reads the tier as
well as the status.** A plan is committed by the maintainer's read,
which is ``task ready``; starting a ``backlog`` task would commit a plan
nobody has read, so ``start_refusals`` sends it there instead. A status
is one line anybody can edit, so it is not the only witness: a
directory still in ``backlog/`` has not been read either, whatever its
status says, and one in ``archive/`` is finished. ``start`` therefore
never moves a directory out of either. ``ready`` and ``review`` take any
status, as they always have.

**A directory out of its tier is moved even when the status is already
the target.** A status set by hand and never moved is the shape that
fails the pre-commit hook. ``task ready`` is what repairs it — the read
it records is what the backlog was waiting for — and ``review`` repairs
it the same way; ``start`` refuses it, for the reason above.

**The commit takes the task's directory in every tier**, moving or not.
``task organize`` stages a move and commits nothing, so the move rides
the task's next transition — both sides of it, which a commit naming
only the tier the task is in now would split. That is also why
``NEXT_TRANSITION`` can say what commits an edit left in a task's
directory: whichever transition comes next takes all of it.

Before this, only accepting was a command. The other three were prose in
a skill, and prose does not stage a directory: a task arrived in the
store untracked, so the first ``task organize`` after it failed with
"source directory is empty", and the records an execution wrote reached
the archive in no commit at all.

**Nothing to commit is an answer, not a failure.** Re-running a
transition after the maintainer has asked for edits is ordinary, and so
is running one twice. It reports that the task is already where it was
being moved to, and writes nothing.

``plan`` decides and touches nothing; ``perform`` is the only writer.
The split is the one ``accept.py`` established, for the same reason: the
rules are then testable with no git repository at all.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from ..configuration import Identity
from ..repository import commit_paths
from ..roadmap.loading import TASK_META_FILE, load_roadmap
from ..roadmap.model import Roadmap, Task
from .fields import set_status
from .refusal import Refusal
from .tiers import (
    ARCHIVE_TIER,
    BACKLOG_TIER,
    NESTED_TIERS,
    TASKS_DIRECTORY,
    WORKING_SET_TIER,
    organize,
    tier_for_status,
    tier_of,
)


# The status each skill leaves a task in. Named here rather than spelled
# at the call sites, because the command, the commit message and the
# tier all have to read the same word.
READY_STATUS = "ready"
REVIEW_STATUS = "review"
IN_PROGRESS_STATUS = "in-progress"

# The status a task waits in for something outside it. No command moves
# a task into it; ``start`` is the way back out.
BLOCKED_STATUS = "blocked"

# The status a plan nobody has read yet sits in. Starting from it is
# refused, and the refusal names the command that records the read.
BACKLOG_STATUS = "backlog"

# What ``task start`` moves a task from: ready to begin, sent back from
# review, unblocked, or resumed. Every other status is refused — backlog
# for the reason above, and a finished task because it is finished.
STARTS_FROM = (READY_STATUS, REVIEW_STATUS, BLOCKED_STATUS,
               IN_PROGRESS_STATUS)

# The transition a task in each status takes next, which is the command
# that commits an edit left in its directory: every transition commits
# the task's whole directory. A final status has none — no command moves
# a finished task — and neither has a status the schema does not know.
NEXT_TRANSITION = {
    BACKLOG_STATUS: "ready",
    READY_STATUS: "start",
    BLOCKED_STATUS: "start",
    IN_PROGRESS_STATUS: "review",
    REVIEW_STATUS: "accept",
}

# Every tier a task's directory can sit in, the working set first.
TIERS = (WORKING_SET_TIER, *NESTED_TIERS)


@dataclass(frozen=True)
class Transition:
    """One task moving to a status, and where that puts its directory."""

    task_id: str
    title: str
    previous_status: str
    status: str
    source: str
    destination: str

    @property
    def moves(self) -> bool:
        """Whether the tier this status implies is a different one."""
        return self.source != self.destination

    @property
    def changes_status(self) -> bool:
        return self.previous_status != self.status

    @property
    def paths(self) -> tuple[str, ...]:
        """What the commit is limited to: the task's directory in every
        tier, the source first and the destination next.

        Both sides of a move, because a commit naming only the
        destination leaves the deletion behind — and a task in two
        tiers at once is what ``task check`` reports as an id two
        directories claim. The tiers it is not moving between, because
        ``task organize`` stages a move and commits nothing: a later
        transition that does not move the task would otherwise commit
        the new side alone, and leave the deletion staged in a tier
        ``task check`` no longer sees. A path git has nothing to record
        for is dropped by ``commit_paths``.
        """
        return tuple(dict.fromkeys(
            (self.source, self.destination,
             *tier_directories(PurePosixPath(self.source).name))))


def tier_directories(name: str) -> tuple[str, ...]:
    """Where a task's directory would sit in each tier.

    Args:
        name: the directory's own name, ``<id>-<slug>``.

    Returns:
        One path per tier, relative to the roadmap root, the working
        set first.
    """
    return tuple(PurePosixPath(TASKS_DIRECTORY, tier, name).as_posix()
                 for tier in TIERS)


def next_command(task_id: str, status: str) -> str | None:
    """The command that commits an edit left in this task's directory.

    Args:
        task_id: the task the edit is in.
        status: the status the task has now.

    Returns:
        The task's next transition as a command line, or None for a
        status no transition moves a task from.
    """
    verb = NEXT_TRANSITION.get(status)
    return None if verb is None else f"roady task {verb} {task_id}"


def plan(roadmap: Roadmap, task: Task, status: str | None = None
         ) -> Transition:
    """What moving [task] to [status] would do. Nothing is written.

    Args:
        roadmap: the loaded roadmap the task was found in.
        task: the task to move.
        status: the status to move it to, or None to commit it where it
            stands — which is what `task-create` needs, having just
            written a task that has no previous status to leave.

    Returns:
        The transition, including where the directory ends up.
    """
    becomes = task.status if status is None else status
    destination = PurePosixPath(
        TASKS_DIRECTORY, tier_for_status(becomes), task.name)
    return Transition(
        task_id=task.id,
        title=task.title,
        previous_status=task.status,
        status=becomes,
        source=task.path,
        destination=destination.as_posix(),
    )


def start_refusals(task: Task) -> tuple[Refusal, ...]:
    """Why this task cannot be started, or nothing when it can.

    The status and the tier are both read, and either refuses: a status
    is one hand-editable line, and the directory is the other witness to
    where the task stands. A function of the task alone, so the rule is
    tested with no git.

    Args:
        task: the task the id resolved to.

    Returns:
        One refusal, or none. The backlog's comes first, because its
        repair — ``task ready`` — is the one a command can make.
    """
    tier = tier_of(task)
    if task.status == BACKLOG_STATUS or tier == BACKLOG_TIER:
        return (_unread(task, tier),)
    if tier == ARCHIVE_TIER or task.status not in STARTS_FROM:
        return (_finished(task, tier),)
    return ()


def _unread(task: Task, tier: str) -> Refusal:
    """The backlog's refusal, naming the tier where the status hides it."""
    where = f"is {task.status}, not {READY_STATUS}"
    if task.status != BACKLOG_STATUS:
        where = f"is {task.status}, but still in {tier}/"
    return Refusal(
        f"{task.id} {where}",
        (f"its plan has not been read; the maintainer records that "
         f"first: roady task ready {task.id}",))


def _finished(task: Task, tier: str) -> Refusal:
    """A finished task's refusal, naming the tier where the status
    would otherwise read as one start takes."""
    where = f"is {task.status}"
    if task.status in STARTS_FROM:
        where += f", but still in {tier}/"
    return Refusal(
        f"{task.id} {where}, which task start does not move from",
        (f"it starts a task that is {', '.join(STARTS_FROM)}, and "
         f"never one in {BACKLOG_TIER}/ or {ARCHIVE_TIER}/",))


def perform(roadmap: Roadmap, change: Transition, identity: Identity,
            message: str) -> str | None:
    """Make the transition, and commit it in the store.

    The order is forced, not preferred. ``organize`` derives a task's
    destination from the status **as loaded**, so a roadmap read before
    the edit still sees the old one, concludes the task is in its tier
    and moves nothing: the status has to be on disk and the roadmap
    re-read before the move.

    Args:
        roadmap: the loaded roadmap, in the store to write in.
        change: the transition to make.
        identity: who the store's commits are made by.
        message: what that commit says.

    Returns:
        The hash of the commit written, or None when there was nothing
        to commit.

    Raises:
        TaskError: the metadata file does not hold one status line.
        RoadyError: git refused the move or the commit. What was
            written is left where it is: the partial state is the one
            the maintainer finishes by hand, and code running after
            something already went wrong is code nobody has run.
    """
    if change.changes_status:
        set_status(roadmap.root / change.source / TASK_META_FILE,
                   change.status)
    if change.moves:
        organize(load_roadmap(roadmap.root), (change.task_id,))
    return commit_paths(roadmap.root, message, identity.name,
                        identity.email, change.paths)


def message(verb: str, change: Transition) -> str:
    """What the store's own commit says about this transition.

    Short, and the same shape every time, because nothing reads it and
    everyone greps it: the verb and the id in the subject, the title
    below it. Accepting adds to this rather than replacing it — see
    ``accept.store_message``.
    """
    return titled_message(verb, change.task_id, change.title)


def titled_message(verb: str, task_id: str, title: str) -> str:
    """The verb and the id in the subject, the title below it.

    Every store commit roady writes about one task has this shape —
    ``task place`` too, which is a write and not a transition.
    """
    return f"chore(roadmap): {verb} {task_id}\n\n{title}\n"
