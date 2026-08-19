"""Accepting a reviewed task: done, archived, and onto its own commit.

Accepting is three edits in two repositories — the status in
``00-meta.yml``, the directory into the archive tier, and both onto a
commit in the store, which names the commit that did the work. The
status edit is the one that gets forgotten, and by the time it is
noticed the branch has usually been merged, which costs an interactive
rebase plus a reset across the other worktrees.

Status stays in ``00-meta.yml``: one source of truth, and deriving it
from commit footers was rejected because ``git log`` is an event store
while a status is state. A footer can still be the *trigger* — that is a
separate question, and this command is what a trigger would run.

**The work is in another repository's history, so nothing here is
amended.** An earlier design folded the transition onto the work's own
commit, which only holds while the store sits inside the repository
being worked on. It usually does not, so the store gets a commit of its
own and records the work's shas instead.

The split is the one ``tiers.py`` established. ``branch_state`` is the
only git reader here; ``refusals``, ``plan`` and ``next_commands`` are
functions of the data it returns, so every rule is tested with no git
repository at all. ``perform`` is the only writer, and the order of its
steps is forced rather than chosen — see the function.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Sequence

from ..configuration import Identity
from ..repository import (
    Commit,
    commit,
    commits_ahead,
    commits_behind,
    current_branch,
    stage,
    uncommitted,
    worktree_holding,
)
from ..roadmap.loading import TASK_META_FILE, load_roadmap
from ..roadmap.model import FINISHED_STATUS, Roadmap, Task
from .fields import set_status
from .refusal import Refusal
from .tiers import TASKS_DIRECTORY, organize, tier_for_status

# The status a task is accepted from. Reaching it is the reviewer's
# judgement, and this command asks for nothing beyond it: whether the
# work is good is not a precondition a tool can check.
ACCEPTS_FROM = "review"

# The branch a task is accepted onto. A named constant rather than an
# argument: a clone whose default branch is something else is not a case
# this repository has.
MAIN_BRANCH = "main"

# What ``git rev-parse --abbrev-ref HEAD`` prints when no branch is
# checked out. git refuses to create a branch by this name, so it cannot
# be mistaken for one.
DETACHED_HEAD = "HEAD"

# The footer naming the task a commit finishes. Read as a cross-check
# and never as a source, so a missing one warns rather than refuses.
CLOSES_FOOTER = "Closes"


@dataclass(frozen=True)
class BranchState:
    """What git says about the branch a task would be accepted on.

    Everything the decision needs, read once. The refusals, the plan and
    the commands printed afterwards are functions of this, which is what
    keeps them testable without a repository.
    """

    branch: str
    commits: tuple[Commit, ...]
    uncommitted: tuple[str, ...]
    behind: int
    main_worktree: Path | None

    @property
    def is_detached(self) -> bool:
        return self.branch == DETACHED_HEAD


@dataclass(frozen=True)
class Acceptance:
    """The transition to make, decided before anything is written."""

    task_id: str
    title: str
    previous_status: str
    status: str
    source: str
    destination: str
    tip: Commit
    commit_count: int
    branch: str
    behind: int
    main_worktree: Path | None
    closed_by_a_commit: bool


def branch_state(root: Path) -> BranchState:
    """Read the branch this command would accept a task on.

    Args:
        root: a directory inside the git working tree to accept in.

    Returns:
        The state every rule below is a function of.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or ``main`` does not resolve there.
    """
    return BranchState(
        branch=current_branch(root),
        commits=commits_ahead(root, MAIN_BRANCH),
        uncommitted=uncommitted(root),
        behind=commits_behind(root, MAIN_BRANCH),
        main_worktree=worktree_holding(root, MAIN_BRANCH),
    )


def refusals(task: Task, state: BranchState) -> tuple[Refusal, ...]:
    """Every reason this task cannot be accepted, not just the first.

    Reporting all of them costs one round trip instead of three. They
    are answered before anything is written, which is what makes
    "refusing leaves the repository as it found it" a property of the
    order rather than of a rollback.

    Args:
        task: the task the id resolved to.
        state: what git says about the branch.

    Returns:
        The refusals that apply, in the order they are checked. Empty
        means the transition can be made.
    """
    found = []
    if task.status != ACCEPTS_FROM:
        found.append(Refusal(
            f"{task.id} is {task.status}, not {ACCEPTS_FROM}"))
    if not state.commits:
        found.append(Refusal(
            f"the tip commit is already reachable from {MAIN_BRANCH}"))
    if state.uncommitted:
        found.append(Refusal(
            "the working tree holds uncommitted changes",
            state.uncommitted))
    if state.is_detached:
        found.append(Refusal(
            "HEAD is detached; there is no branch to merge"))
    return tuple(found)


def plan(task: Task, state: BranchState) -> Acceptance:
    """What accepting this task would do. Nothing is written.

    Args:
        task: a task that :func:`refusals` had nothing to say about.
        state: what git says about the branch.

    Returns:
        The transition, including where the directory goes and which
        commit carries it.
    """
    tier = tier_for_status(FINISHED_STATUS)
    destination = PurePosixPath(TASKS_DIRECTORY, tier, task.name)
    return Acceptance(
        task_id=task.id,
        title=task.title,
        previous_status=task.status,
        status=FINISHED_STATUS,
        source=task.path,
        destination=destination.as_posix(),
        tip=state.commits[0],
        commit_count=len(state.commits),
        branch=state.branch,
        behind=state.behind,
        main_worktree=state.main_worktree,
        closed_by_a_commit=_closed_by_a_commit(task.id, state.commits),
    )


def next_commands(acceptance: Acceptance) -> tuple[str, ...]:
    """What the maintainer runs after this, in the order they run it.

    The merge is printed rather than run: this command writes one commit
    object, on a branch that has not reached ``main``, and merging is
    the maintainer's step. It is addressed at the worktree holding
    ``main``, because a branch checked out elsewhere cannot be merged
    from here.

    Args:
        acceptance: the transition that was planned or made.

    Returns:
        One command per line to print. A branch that is behind
        ``main`` gets the rebase that a fast-forward merge needs first,
        because a printed command that would refuse is worse than none.
    """
    where = ("git" if acceptance.main_worktree is None
             else f"git -C {acceptance.main_worktree}")
    merge = f"{where} merge --ff-only {acceptance.branch}"
    if acceptance.behind:
        return (f"git rebase {MAIN_BRANCH}", merge)
    return (merge,)


def perform(roadmap: Roadmap, acceptance: Acceptance,
            identity: Identity, work: Sequence[str] = ()) -> str:
    """Make the transition, and commit it in the store.

    The order is forced, not preferred. ``organize`` derives a task's
    destination from the status **as loaded**, so a roadmap read before
    the edit still sees ``review``, concludes the task is in its tier
    and moves nothing: the status has to be on disk and the roadmap
    re-read before the move. And ``git mv`` stages the rename of an
    index entry that still holds the old content, so the edit needs its
    own staging afterwards.

    **The whole task directory is staged, not the status file.** What an
    execution leaves behind — the log, the result, a plan it corrected —
    is uncommitted or untracked at exactly this moment, and ``git mv``
    carries an untracked file on disk while leaving it out of the index.
    Staging the metadata alone archived a task whose plan was the one it
    started with and whose log and result were in no commit at all. It
    is one ``git add`` of the destination, and it is what lets accepting
    be the only command the maintainer runs.

    **It commits rather than amends.** The store is a repository of its
    own, and the commit that did the work is in another one — there is
    nothing here to fold the transition into. What joins them is what
    this commit records: the work's shas, given as ``--sha``.

    Args:
        roadmap: the loaded roadmap, in the store to write in.
        acceptance: the transition to make.
        identity: who the store's commits are made by.
        work: the commits that did the work, as ``<repo>@<sha>``.

    Returns:
        The hash of the commit written in the store.

    Raises:
        TaskError: the metadata file does not hold one status line.
        RoadyError: git refused the move, the staging or the commit.
            The edit and the rename are left staged where they are: the
            partial state is the one the maintainer finishes by hand,
            and code running after something already went wrong is code
            nobody has run.
    """
    set_status(roadmap.root / acceptance.source / TASK_META_FILE,
               acceptance.status)
    organize(load_roadmap(roadmap.root), (acceptance.task_id,))
    stage(roadmap.root, roadmap.root / acceptance.destination)
    return commit(roadmap.root, store_message(acceptance, work),
                  identity.name, identity.email)


def store_message(acceptance: Acceptance,
                  work: Sequence[str] = ()) -> str:
    """What the store's own commit says about this transition.

    Short, and the same shape every time, because nothing reads it and
    everyone greps it: the id in the subject, the title below it, the
    work commits it belongs to, and the footer a scan finds exactly
    once across the repositories a change touched.
    """
    lines = [f"chore(roadmap): accept {acceptance.task_id}", "",
             acceptance.title]
    if work:
        lines.extend(["", f"Work: {', '.join(work)}"])
    lines.extend(["", f"{CLOSES_FOOTER} {acceptance.task_id}"])
    return "\n".join(lines) + "\n"


def _closed_by_a_commit(task_id: str, commits: tuple[Commit, ...]) -> bool:
    """Does any commit on the branch say it finishes this task?

    Every commit, not the tip alone: a task may land as two commits with
    the footer on the first, and reading the tip alone would warn about
    a branch that is correct.
    """
    footer = f"{CLOSES_FOOTER} {task_id}".lower()
    return any(footer in commit.message.lower() for commit in commits)
