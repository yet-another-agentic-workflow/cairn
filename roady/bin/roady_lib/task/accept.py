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
only git reader here; ``refusals`` and ``plan`` are functions of the
data it returns, so every rule is tested with no git repository at all.
``perform`` and ``land`` are the writers, and the order of ``land``'s
steps is forced rather than chosen — see the function.

``next_commands`` used to hand the maintainer a merge line to paste.
``land`` runs it, so the line is now printed as it happens rather than
as advice.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Sequence

from ..configuration import Identity
from ..repository import (
    Commit,
    commits_ahead,
    commits_behind,
    current_branch,
    uncommitted,
    worktree_holding,
)
from ..roadmap.model import FINISHED_STATUS, Roadmap, Task
from . import landing, transition
from ..errors import RoadyError
from .refusal import Refusal
from .tiers import TASKS_DIRECTORY, tier_for_status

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
            f"the tip commit is already reachable from {MAIN_BRANCH}",
            (f"if {MAIN_BRANCH} already holds the work, name its commit "
             f"to record it: --sha <repo>@<hash>",)))
    if state.uncommitted:
        found.append(Refusal(
            "the working tree holds uncommitted changes",
            state.uncommitted))
    if state.is_detached:
        found.append(Refusal(
            "HEAD is detached; there is no branch to merge"))
    if state.behind:
        found.append(Refusal(
            f"the branch is behind {MAIN_BRANCH} by {state.behind}",
            (f"it cannot fast-forward onto {MAIN_BRANCH}, and this "
             f"command only ever moves a pointer forward; rebase it "
             f"first: git rebase {MAIN_BRANCH}",
             f"if {MAIN_BRANCH} already holds the work another way — "
             f"squashed or cherry-picked — record that commit from a "
             f"branch level with {MAIN_BRANCH}: --sha <repo>@<hash>")))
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
        closed_by_a_commit=closed_by_a_commit(task.id, state.commits),
    )


def perform(roadmap: Roadmap, acceptance: Acceptance,
            identity: Identity, work: Sequence[str] = ()) -> str:
    """Make the transition, and commit it in the store.

    **The steps themselves are ``transition.perform``'s**, because
    accepting is the same status change every other skill ends in. What
    is accepting's own is the preconditions above it and the message it
    writes.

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
        The hash of the commit written in the store, or None when the
        task was already done and archived and there was nothing left
        to write.

    Raises:
        TaskError: the metadata file does not hold one status line.
        RoadyError: git refused the move or the commit. What was
            written is left where it is: the partial state is the one
            the maintainer finishes by hand, and code running after
            something already went wrong is code nobody has run.
    """
    return transition.perform(
        roadmap, as_transition(acceptance), identity,
        store_message(acceptance, work))


def as_transition(acceptance: Acceptance) -> transition.Transition:
    """The general transition this acceptance is a case of.

    Accepting is the same three steps as every other status change,
    with the preconditions and the message being what is its own. Public
    because the command reads its commit back by the transition's paths,
    as every other status change is read.
    """
    return transition.Transition(
        task_id=acceptance.task_id,
        title=acceptance.title,
        previous_status=acceptance.previous_status,
        status=acceptance.status,
        source=acceptance.source,
        destination=acceptance.destination,
    )


def store_message(acceptance: Acceptance,
                  work: Sequence[str] = ()) -> str:
    """What the store's own commit says about this transition.

    Short, and the same shape every time, because nothing reads it and
    everyone greps it: the id in the subject, the title below it, the
    work commits it belongs to, and the footer a scan finds exactly
    once across the repositories a change touched.
    """
    return recorded_message(acceptance.task_id, acceptance.title, work)


def recorded_message(task_id: str, title: str,
                     work: Sequence[str] = ()) -> str:
    """The accepting commit's message, from what it is made of.

    Both ways of accepting write it — landing a branch, and recording
    work ``main`` already holds — so every accept greps the same.
    """
    lines = [f"chore(roadmap): accept {task_id}", "", title]
    if work:
        lines.extend(["", f"Work: {', '.join(work)}"])
    lines.extend(["", f"{CLOSES_FOOTER} {task_id}"])
    return "\n".join(lines) + "\n"


def closed_by_a_commit(task_id: str, commits: Sequence[Commit]) -> bool:
    """Does any of these commits say it finishes this task?

    Every commit, not the tip alone: a task may land as two commits with
    the footer on the first, and reading the tip alone would warn about
    a branch that is correct. Public because recording work ``main``
    already holds runs the same cross-check over the commits ``--sha``
    named.
    """
    footer = f"{CLOSES_FOOTER} {task_id}".lower()
    return any(footer in commit.message.lower() for commit in commits)


@dataclass(frozen=True)
class Landed:
    """What accepting actually did, and what it did not get to.

    Two repositories and no transaction between them, so a failure
    halfway is a real state rather than a case to pretend away. What
    makes it recoverable is that the order is chosen for it and that
    every step left is handed back as the command that does it.
    """

    ran: tuple[str, ...]
    committed: str | None
    remaining: tuple[str, ...]
    failure: str | None

    @property
    def finished(self) -> bool:
        return self.failure is None


def land(roadmap: Roadmap, acceptance: Acceptance,
         place: landing.Landing, identity: Identity,
         work: Sequence[str], announce: Callable[[str], None]) -> Landed:
    """Merge the branch, record the transition, then tidy up.

    **The order is the recovery plan.** Work on ``main`` with a task
    still in review is a stale board, and re-running accepting fixes
    it. A task marked done over work that never reached ``main`` is a
    board that lies, and nothing later notices. So the merge goes
    first, the store follows it, and putting the worktree back — which
    changes nothing either repository records — goes last.

    Nothing is rolled back, because nothing here can be: what is left
    is reported as the commands that finish it.

    Args:
        roadmap: the loaded roadmap, in the store to write in.
        acceptance: the transition, already refused or not.
        place: where the branches go, already refused or not.
        identity: who the store's commits are made by.
        work: the commits that did the work, as ``<repo>@<sha>``.
        announce: told each command before it runs, so a step that
            hangs or fails is one the reader has already seen.

    Returns:
        What ran, what was committed, and what is left.
    """
    steps = _steps(roadmap, acceptance, place, identity, work)
    ran: list[str] = []
    committed = None
    for index, (rendered, perform_step) in enumerate(steps):
        announce(rendered)
        try:
            committed = perform_step() or committed
        except RoadyError as error:
            return Landed(tuple(ran), committed,
                          tuple(line for line, _ in steps[index:]),
                          str(error))
        ran.append(rendered)
    return Landed(tuple(ran), committed, (), None)


def _steps(roadmap: Roadmap, acceptance: Acceptance,
           place: landing.Landing, identity: Identity,
           work: Sequence[str]
           ) -> list[tuple[str, Callable[[], str | None]]]:
    """Everything accepting does, paired with the line that says so.

    One value per step, so the command printed and the command run
    cannot drift — the reason for printing them at all is that these
    write repositories the maintainer is not standing in.
    """
    merge = landing.merge_step(place)
    store = landing.GitStep(
        roadmap.root,
        ("commit", "--", *as_transition(acceptance).paths))
    merging = (merge.rendered, lambda: _ran(landing.run, merge))
    recording = (store.rendered,
                 lambda: perform(roadmap, acceptance, identity, work))
    # Ordinarily the merge goes first: work on ``main`` with a task
    # still in review is a stale board that re-running this fixes,
    # where a task marked done over work that never landed is a board
    # that lies. Where the store *is* this repository the commit lands
    # on the branch being merged, so it has to come first or the branch
    # carries something ``main`` does not.
    steps: list[tuple[str, Callable[[], str | None]]] = (
        [recording, merging] if place.shares_repository
        else [merging, recording])
    for step in landing.tidy_steps(place):
        steps.append((step.rendered,
                      lambda step=step: _ran(landing.run, step)))
    return steps


def rehearse(roadmap: Roadmap, acceptance: Acceptance,
             place: landing.Landing, identity: Identity,
             work: Sequence[str]) -> tuple[str, ...]:
    """The commands a real run would issue, in order, running none.

    What ``--dry-run`` prints. It comes from the same list ``land``
    walks, so the rehearsal cannot describe a run that would not
    happen.
    """
    return tuple(rendered for rendered, _ in
                 _steps(roadmap, acceptance, place, identity, work))


def _ran(run, step) -> None:
    """Run a step and answer nothing, so only the commit reports a hash."""
    run(step)
    return None
