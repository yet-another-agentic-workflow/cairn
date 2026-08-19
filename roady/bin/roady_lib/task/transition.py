"""Moving a task to its next status, and committing that in the store.

Every skill ends in one. `task-create` leaves a task written down,
`task-prepare` leaves it ready, `task-execute` leaves it in review, and
the maintainer accepts it. All four are the same three steps — the
status in ``00-meta.yml``, the directory into the tier that status
implies, and both committed in the store — so they are one function with
the status varying, rather than four skills each remembering the order.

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
from .tiers import TASKS_DIRECTORY, organize, tier_for_status


# The status each skill leaves a task in. Named here rather than spelled
# at the call sites, because the command, the commit message and the
# tier all have to read the same word.
READY_STATUS = "ready"
REVIEW_STATUS = "review"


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
        """What the commit is limited to.

        Both sides of a move, because a commit naming only the
        destination leaves the deletion behind — and a task in two
        tiers at once is what ``task check`` reports as an id two
        directories claim.
        """
        if self.moves:
            return (self.source, self.destination)
        return (self.source,)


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
    return (f"chore(roadmap): {verb} {change.task_id}\n\n"
            f"{change.title}\n")
