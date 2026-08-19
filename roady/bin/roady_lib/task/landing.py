"""Where a task's branch goes once the task is accepted.

Accepting used to print a merge line for the maintainer to paste. This
is that line, and the three that follow it: the branch lands on ``main``,
the worktree returns to the branch it lives on, and the task's branch —
now merged and therefore saying nothing new — is deleted.

**Every move is a fast-forward, and every one is checked first.** A
rebase here would be the wrong tool twice over: it can conflict, and a
tool that stops halfway through a rebase has left the maintainer holding
a working tree in a state they did not ask for. So the question asked of
each step is only "does this pointer move forward", it is asked of all
of them before anything is written, and a no is a refusal with a reason.

**A worktree has a home branch.** Several checkouts of one repository
each sit on a branch of their own — ``agent1`` in ``…/agent1`` — and
`task-execute` cuts the task's branch from ``main`` inside one of them.
Accepting has to put that worktree back, both because it is where the
maintainer left it and because a branch cannot be deleted while it is
checked out. The home branch is the one named after the directory, and
``main`` where there is no such branch, which is the plain checkout.

**A store inside the worked repository reverses one order.** Usually
the board is a repository of its own and its commit is nothing to do
with this branch. Where it is a directory in *this* repository, the
commit lands on the branch being merged — so it has to be made before
the merge, or the branch carries a commit ``main`` does not and
``git branch --delete`` rightly refuses it. ``shares_repository`` is
that question, and ``accept.land`` is what reads it.

Nothing here prints, and nothing here decides *whether* to land. It
reads, it judges, and it hands back the git commands; ``accept.land``
runs them in order and says what it ran.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..repository import (
    branch_checkouts,
    is_ancestor,
    repository_root,
    run_git,
    worktree_holding,
)
from .refusal import Refusal

# The branch a task lands on. The same constant ``accept`` compares
# against, and for the same reason: a clone whose default branch is
# something else is not a case this repository has.
MAIN_BRANCH = "main"


@dataclass(frozen=True)
class GitStep:
    """One git command, as data.

    Printed and run from the same value, so the line the maintainer
    reads cannot drift from the command that ran — which is the whole
    point of printing it.
    """

    root: Path
    arguments: tuple[str, ...]

    @property
    def rendered(self) -> str:
        """The command, as a line that can be pasted.

        The directory is resolved because a store is named relative to
        the repository it serves, and ``…/agent1/../roadmap`` is a
        working path that reads as a mistake.
        """
        return (f"git -C {self.root.resolve()} "
                f"{' '.join(self.arguments)}")


@dataclass(frozen=True)
class Landing:
    """What accepting will do to the branches, decided before any write."""

    root: Path
    branch: str
    home_branch: str
    home_exists: bool
    home_holder: Path | None
    main_worktree: Path | None
    home_reaches_tip: bool
    shares_repository: bool

    @property
    def returns_home(self) -> bool:
        """Whether the worktree has somewhere to go that is not ``main``."""
        return self.home_branch != MAIN_BRANCH


def read(root: Path, store: Path, branch: str) -> Landing:
    """What git says about landing [branch] from [root].

    Args:
        root: the worktree accepting was run in.
        store: where the board is, which is usually a repository of its
            own beside this one and is sometimes a directory inside it.
        branch: the task's branch, checked out there.

    Returns:
        The state every rule below is a function of.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or ``main`` does not resolve there.
    """
    checkouts = {checkout.branch: checkout
                 for checkout in branch_checkouts(root)}
    home = root.name if root.name in checkouts else MAIN_BRANCH
    return Landing(
        root=root,
        branch=branch,
        home_branch=home,
        home_exists=home in checkouts,
        home_holder=checkouts[home].worktree if home in checkouts
        else None,
        main_worktree=worktree_holding(root, MAIN_BRANCH),
        # Against the branch's own tip, because that is what ``main``
        # will be once the merge has run — the home branch has to
        # fast-forward onto the *merged* main, not the current one.
        home_reaches_tip=(home in checkouts
                          and is_ancestor(root, home, branch)),
        shares_repository=(repository_root(store)
                           == repository_root(root)),
    )


def refusals(landing: Landing) -> tuple[Refusal, ...]:
    """Every reason the branches cannot be landed, not just the first.

    Answered before anything is written, which is what makes "a refusal
    leaves both repositories as it found them" a property of the order
    rather than of a rollback.

    Args:
        landing: what git says about the branches.

    Returns:
        The refusals that apply. Empty means the landing can be made.
    """
    found = []
    if not landing.home_exists:
        found.append(Refusal(
            f"no branch '{landing.home_branch}' to return "
            f"{landing.root.name} to",
            (f"this worktree is named {landing.root.name}, so that is "
             f"the branch it goes back to; create it, or accept from a "
             f"worktree whose branch exists",)))
    elif landing.home_holder not in (None, landing.root):
        found.append(Refusal(
            f"'{landing.home_branch}' is checked out in "
            f"{landing.home_holder}",
            ("a branch is checked out once across every worktree, so "
             "this one cannot switch to it",)))
    elif not landing.home_reaches_tip:
        found.append(Refusal(
            f"'{landing.home_branch}' would not fast-forward onto "
            f"{landing.branch}",
            (f"it carries commits {landing.branch} does not; rebase or "
             f"merge it yourself, then accept again",)))
    return tuple(found)


def merge_step(landing: Landing) -> GitStep:
    """The one command that puts the branch on ``main``.

    Two shapes, because ``main`` is a branch like any other: where a
    worktree holds it the merge runs *there*, and where nothing holds it
    the ref is moved by fetching this repository into itself — which
    refuses a non-fast-forward exactly as ``--ff-only`` does.
    """
    if landing.main_worktree is not None:
        return GitStep(landing.main_worktree,
                       ("merge", "--ff-only", landing.branch))
    return GitStep(landing.root,
                   ("fetch", ".", f"{landing.branch}:{MAIN_BRANCH}"))


def tidy_steps(landing: Landing) -> tuple[GitStep, ...]:
    """Putting the worktree back, and dropping the branch behind it.

    In this order because a branch cannot be deleted while it is
    checked out, and ``--delete`` rather than ``--force``: it refuses a
    branch that is not merged, which after the step above cannot
    happen — and if it somehow did, refusing is the right answer.

    The fast-forward is skipped when home *is* ``main``, which the
    merge has already moved.
    """
    steps = [GitStep(landing.root, ("switch", landing.home_branch))]
    if landing.returns_home:
        steps.append(GitStep(landing.root,
                             ("merge", "--ff-only", MAIN_BRANCH)))
    steps.append(GitStep(landing.root,
                         ("branch", "--delete", landing.branch)))
    return tuple(steps)


def run(step: GitStep) -> None:
    """Run one step, letting git say why when it will not.

    Raises:
        RoadyError: git refused. The steps before this one stand; what
            is left is the caller's to report.
    """
    run_git(step.root, *step.arguments)
