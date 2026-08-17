"""Where this repository is, and what it holds.

Two groups need the same answer to "where is the root?" — the roadmap
group, which hangs ``doc/roadmap/`` off it, and the task group, which
reports findings relative to it. One expression, one place.

``tracked_files`` is the honest answer to "what does the repository
hold": git already knows, and its answer excludes what is generated.
``branch_checkouts`` answers the other question the worktrees raise —
which local branches exist, and which directory has each of them checked
out.

The writers are ``move_tracked``, ``stage`` and ``amend_head``, and all
three write through git rather than around it — a rename git has staged
is a rename in ``git status`` and follows the file in ``git log
--follow``, and an amend runs the hooks a commit runs. What they write
is decided by the caller; nothing here has an opinion about when.

Every command runs through ``_git_output``, which fails when git fails.
An exit code is never an answer here — ``task/hook.py`` is the one place
that needs one, and it says so.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from .errors import CairnError

# This module sits in cairn_lib -> bin -> the repository root.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

# How many characters of a hash a person reads in a line of output.
ABBREVIATED_HASH = 7


@dataclass(frozen=True)
class Commit:
    """One commit: what it is called, and what it says.

    The whole message rather than the subject, because the footer is
    part of what a caller asks a commit about.
    """

    hash: str
    message: str

    @property
    def short(self) -> str:
        """The hash as a line of output names it."""
        return self.hash[:ABBREVIATED_HASH]

    @property
    def subject(self) -> str:
        """The first line of the message, or "" when there is none."""
        lines = self.message.splitlines()
        return lines[0] if lines else ""


@dataclass(frozen=True)
class Checkout:
    """A local branch, and the worktree that has it checked out.

    Worktrees sharing one ``.git`` can hold a branch once at most, so
    the two together say everything about where a branch is being
    worked: a branch nobody has checked out carries ``None``.
    """

    branch: str
    worktree: Path | None


def tracked_files(root: Path = REPOSITORY_ROOT) -> tuple[Path, ...]:
    """Every file git tracks in ``root``, relative to it.

    Args:
        root: a git working tree; the repository this tool ships in by
            default.

    Returns:
        The tracked paths, in git's order, relative to ``root``.

    Raises:
        CairnError: git is not installed, or ``root`` is not a working
            tree.
    """
    listing = _git_output(root, "ls-files", "-z")
    return tuple(Path(name) for name in listing.split("\0") if name)


def move_tracked(root: Path, source: Path, destination: Path) -> None:
    """Move a tracked path, and stage the rename.

    ``git mv`` rather than a plain rename, because both sides staged is
    what makes the move show up as a rename before it is committed. The
    move needs no clean working tree: it routinely follows an
    uncommitted edit to the file it is moving.

    Args:
        root: a directory inside the git working tree holding both
            paths; git finds the top level from there.
        source: the path to move, as git can address it.
        destination: where it goes. Its parent has to exist.

    Raises:
        CairnError: git is not installed, ``root`` is not a working
            tree, or git refused the move — an untracked source, or a
            destination that is already there.
    """
    _git_output(root, "mv", str(source), str(destination))


def current_branch(root: Path) -> str:
    """The branch checked out in ``root``.

    Args:
        root: a directory inside the git working tree to ask about.

    Returns:
        The branch name, or ``"HEAD"`` on a detached head. git refuses
        to create a branch called ``HEAD``, so that answer is
        unambiguous — which is why this asks ``--abbrev-ref`` rather
        than ``symbolic-ref``, whose answer to the same question is an
        exit code.

    Raises:
        CairnError: git is not installed, or ``root`` is not a working
            tree.
    """
    return _git_output(root, "rev-parse", "--abbrev-ref", "HEAD").strip()


def commits_ahead(root: Path, base: str) -> tuple[Commit, ...]:
    """The commits ``HEAD`` carries that ``base`` does not.

    One call answers three questions: whether ``HEAD`` is already
    reachable from ``base`` (the answer is empty), how many commits the
    branch carries, and what each of them says.

    Args:
        root: a directory inside the git working tree.
        base: the revision to compare against, usually a branch name.

    Returns:
        The commits in ``base..HEAD``, newest first.

    Raises:
        CairnError: git is not installed, ``root`` is not a working
            tree, or ``base`` does not resolve.
    """
    listing = _git_output(root, "log", "-z", "--format=%H%n%B",
                          f"{base}..HEAD")
    return tuple(_commit(record) for record in listing.split("\0")
                 if record.strip())


def commits_behind(root: Path, base: str) -> int:
    """How many commits ``base`` carries that ``HEAD`` does not.

    Zero means ``base`` is an ancestor of ``HEAD``, which is what a
    fast-forward merge of ``HEAD`` into ``base`` needs.

    Args:
        root: a directory inside the git working tree.
        base: the revision to compare against, usually a branch name.

    Returns:
        The number of commits in ``HEAD..base``.

    Raises:
        CairnError: git is not installed, ``root`` is not a working
            tree, or ``base`` does not resolve.
    """
    counted = _git_output(root, "rev-list", "--count", f"HEAD..{base}")
    return int(counted.strip())


def uncommitted(root: Path) -> tuple[str, ...]:
    """Everything in the working tree that is not in a commit.

    Args:
        root: a directory inside the git working tree. The answer covers
            the whole tree, not just that directory.

    Returns:
        One porcelain line per path — staged, modified and untracked
        alike, each already relative to the repository root. Empty means
        a clean tree.

    Raises:
        CairnError: git is not installed, or ``root`` is not a working
            tree.
    """
    listing = _git_output(root, "status", "--porcelain")
    return tuple(line for line in listing.splitlines() if line.strip())


def worktree_holding(root: Path, branch: str) -> Path | None:
    """Where ``branch`` is checked out, if it is checked out anywhere.

    Worktrees sharing one ``.git`` can only hold a branch once, so a
    command addressed at another branch has to name the directory that
    holds it.

    Args:
        root: a directory inside any of the working trees.
        branch: the branch to look for, without ``refs/heads/``.

    Returns:
        The worktree's directory, or ``None`` when no worktree holds
        that branch.

    Raises:
        CairnError: git is not installed, or ``root`` is not a working
            tree.
    """
    listing = _git_output(root, "worktree", "list", "--porcelain")
    wanted = f"branch refs/heads/{branch}"
    directory: Path | None = None
    for line in listing.splitlines():
        if line.startswith(_WORKTREE_RECORD):
            directory = Path(line[len(_WORKTREE_RECORD):])
        elif line == wanted:
            return directory
    return None


def branch_checkouts(root: Path) -> tuple[Checkout, ...]:
    """Every local branch, and where each one is checked out.

    One call rather than a branch list joined against the worktree
    list: the ref itself knows which working tree holds it, so asking
    the refs answers both halves at once.

    Args:
        root: a directory inside any of the working trees. The answer
            covers the whole repository, not just that worktree.

    Returns:
        One ``Checkout`` per local branch, in git's order — refs sorted
        by their full name.

    Raises:
        CairnError: git is not installed, ``root`` is not a working
            tree, or git is too old to answer where a branch is checked
            out.
    """
    listing = _git_output(root, "for-each-ref",
                          f"--format={_CHECKOUT_FORMAT}", "refs/heads")
    return tuple(_checkout(line) for line in listing.splitlines()
                 if line.strip())


def stage(root: Path, *paths: Path) -> None:
    """Stage the content of paths git already knows about.

    ``move_tracked`` stages a rename with the content the index held, so
    a file that was edited before it moved needs this afterwards.

    Args:
        root: a directory inside the git working tree.
        paths: the files to stage.

    Raises:
        CairnError: git is not installed, ``root`` is not a working
            tree, or a path is not in it.
    """
    _git_output(root, "add", "--", *(str(path) for path in paths))


def amend_head(root: Path) -> str:
    """Fold what is staged into the tip commit, keeping its message.

    The hooks run, as they do for any commit: a guard that the amended
    commit would fail is a guard worth hearing from.

    Args:
        root: a directory inside the git working tree.

    Returns:
        The hash of the amended commit, which is a new one.

    Raises:
        CairnError: git is not installed, ``root`` is not a working
            tree, there is no commit to amend, a hook refused, or git
            has no identity configured.
    """
    _git_output(root, "commit", "--amend", "--no-edit")
    return _git_output(root, "rev-parse", "HEAD").strip()


# What ``git worktree list --porcelain`` calls the line holding a path.
_WORKTREE_RECORD = "worktree "

# One line per branch: its short name, a tab, and the working tree
# holding it — empty when none does. A tab, because a branch name may
# not contain one while a directory may.
_CHECKOUT_FORMAT = "%(refname:short)%09%(worktreepath)"


def _checkout(line: str) -> Checkout:
    """One ``_CHECKOUT_FORMAT`` line: the branch, then where it lives."""
    branch, _, worktree = line.partition("\t")
    return Checkout(branch=branch,
                    worktree=Path(worktree) if worktree else None)


def _commit(record: str) -> Commit:
    """One ``%H%n%B`` record: the hash, then the whole message."""
    hash_, _, message = record.partition("\n")
    return Commit(hash=hash_.strip(), message=message.strip())


def _git_output(root: Path, *arguments: str) -> str:
    """Run one git command that has to succeed, and return its stdout."""
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), *arguments],
            capture_output=True, text=True, check=False,
        )
    except FileNotFoundError as error:
        raise CairnError(
            "git is required to read what this repository holds; "
            "install it and try again"
        ) from error
    if completed.returncode != 0:
        raise CairnError(
            f"git {' '.join(arguments)} failed in {root}: "
            f"{completed.stderr.strip()}"
        )
    return completed.stdout
