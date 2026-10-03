"""What a repository holds, asked of git.

Which repository that is stays the caller's question — every function
here takes a path and asks git about *that* tree. It matters because
there are routinely two: the one being worked on, and the store holding
its tasks, which is usually a sibling with a git of its own.
``repository_root`` is how a caller holding only a path finds the top of
the tree it is in.

``present_files`` is the honest answer to "what does the working tree
hold": git already knows, its answer leaves out what is ignored, and a
file written this session is in it. ``branches``, ``tree_directories``
and ``worktrees`` widen that to what *every* branch and every working
tree holds, because three worktrees share one ``.git`` here and a
question about identity is a question about all of them.
``branch_checkouts`` answers the narrower half of the same question
from the refs' side — which local branches exist, and which directory
has each of them checked out.

``last_commit_date`` asks along the other axis: not what a tree holds
now, but when git last recorded a change to one path. Two records' dates
are what say that one has overtaken the other, so a board can notice
that a plan is older than the work it depends on without anybody having
written a date down.

``committed_files``, ``committed_deletions``, ``uncommitted_files`` and
``files_under`` are what a store write is read back by: what its commit
carried, and what it left. They are asked after the write rather than
worked out from what the command meant to write, because a report built
from the intent says the same thing whether the staging worked or not.

The writers are ``move_path`` and ``commit_paths``, and both write
through git rather than around it — a rename git has staged is a rename
in ``git status`` and follows the file in ``git log --follow``, and a
commit runs the hooks a commit runs. What they write is decided by the
caller; nothing here has an opinion about when.

``commit_paths`` is limited to a pathspec, and that is not a
convenience. One store is worked by every worktree at once, so a plain
commit would write whatever another agent had staged a second earlier,
under a message about somebody else's task.

Every command runs through ``_git_output``, which fails when git fails.
An exit code is never an answer here — ``task/hook.py`` is the one place
that needs one, and it says so.

**A hook's environment names one repository, and every call here names
its own.** git exports ``GIT_DIR`` and ``GIT_INDEX_FILE`` to a hook run
in a linked worktree, and a git call that inherits them is answered by
that worktree's repository whatever ``-C`` says — so a question about
the store, asked from ``task check`` in a pre-commit hook, came back
answered by the repository being committed. Every call runs without
them but one: ``present_files`` is asked about the tree being committed,
and the index that commit is built from is the one it reads.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from .errors import RoadyError

# How many characters of a hash a person reads in a line of output.
ABBREVIATED_HASH = 7

# Where git keeps the two kinds of branch. A ref under the first is one
# somebody here can move; a ref under the second belongs to a remote.
LOCAL_BRANCH_PREFIX = "refs/heads/"
REMOTE_BRANCH_PREFIX = "refs/remotes/"

# What git exports to a hook to name the repository it runs for. Each
# one, inherited, overrides the tree a call names with ``-C``.
HOOK_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


@dataclass(frozen=True)
class Worktree:
    """One working tree sharing this repository's ``.git``.

    ``branch`` is ``None`` on a detached head. That is a state a
    worktree is routinely left in, and never a reason to stop reading
    the list.
    """

    root: Path
    branch: str | None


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


def repository_root(path: Path) -> Path:
    """The top of the working tree ``path`` sits in.

    A store is routinely a repository of its own, beside the one being
    worked on rather than inside it. A question about what *the store's*
    branches claim has to be asked of the store's git, and this is how a
    caller holding only the store's path finds it.

    Args:
        path: a directory inside some working tree.

    Returns:
        Its top level, absolute and with symlinks resolved, so that a
        path under it can be made relative to it.

    Raises:
        RoadyError: git is not installed, or ``path`` is in no working
            tree at all.
    """
    top = _git_output(path, "rev-parse", "--show-toplevel").strip()
    return Path(top).resolve()


def present_files(root: Path) -> tuple[Path, ...]:
    """Every file the working tree holds under ``root``, relative to it.

    Tracked or not, as long as git does not ignore it. A path the index
    still holds but the tree has lost is not one of them, which is why
    the deleted list is subtracted rather than trusted away.

    The one reader that keeps a hook's environment: in a pre-commit
    hook ``root`` is the tree being committed, and the index git names
    there is the one the commit is built from.

    Args:
        root: a git working tree; the repository being worked on.

    Returns:
        The present paths, sorted, relative to ``root``.

    Raises:
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    listing = _git_output(root, "ls-files", "-z", "--cached", "--others",
                          "--exclude-standard", inherit_hook=True)
    gone = frozenset(_names(_git_output(root, "ls-files", "-z",
                                        "--deleted", inherit_hook=True)))
    # Sorted and de-duplicated because git answers neither: the union
    # comes back others-then-cached rather than in one order, and
    # ``--cached`` prints a line per stage while a merge is conflicted.
    return tuple(Path(name) for name in
                 sorted(set(_names(listing)) - gone))


def _names(listing: str) -> tuple[str, ...]:
    """The paths in one NUL-separated ``ls-files`` answer."""
    return tuple(name for name in listing.split("\0") if name)


def move_path(root: Path, source: Path, destination: Path) -> None:
    """Move a path, and stage the rename.

    ``git mv`` rather than a plain rename, because both sides staged is
    what makes the move show up as a rename before it is committed. The
    move needs no clean working tree: it routinely follows an
    uncommitted edit to the file it is moving.

    ``git mv`` refuses a source git holds nothing of, and a task
    directory written this session is exactly that, so the move is
    preceded by an intent-to-add. It is unconditional: on a tracked path
    ``git add -N`` does nothing, and on a tracked-and-modified one it
    leaves the index holding the old content, so the edit stays
    unstaged and the move still shows as a rename.

    Args:
        root: a directory inside the git working tree holding both
            paths; git finds the top level from there.
        source: the path to move, as git can address it.
        destination: where it goes. Its parent has to exist.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or git refused the move — a destination that is
            already there, or a source it can address nothing of.
    """
    _git_output(root, "add", "--intent-to-add", "--", str(source))
    _git_output(root, "mv", str(source), str(destination))


def repository_name(root: Path) -> str:
    """What the repository ``root`` sits in is called.

    The directory holding the shared git directory, not the working
    tree: a linked worktree is one of several checkouts of one
    repository, so a commit recorded as ``agent1@abc1234`` would name
    the checkout it happened to be made in rather than the repository
    whose history holds it.

    Args:
        root: a directory inside some working tree.

    Returns:
        The name of the directory the repository's git directory sits
        in.

    Raises:
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    common = _git_output(root, "rev-parse", "--git-common-dir").strip()
    return (root / common).resolve().parent.name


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
        RoadyError: git is not installed, or ``root`` is not a working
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
        RoadyError: git is not installed, ``root`` is not a working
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
        RoadyError: git is not installed, ``root`` is not a working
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
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    listing = _git_output(root, "status", "--porcelain")
    return tuple(line for line in listing.splitlines() if line.strip())


def uncommitted_files(root: Path, paths: Sequence[str]) -> tuple[str, ...]:
    """Every file under these paths that no commit holds as it stands.

    Staged, modified, deleted and untracked alike, one entry per file:
    an untracked directory is listed file by file rather than collapsed
    into one entry, and a staged rename is its two sides. What git
    ignores is not here, as ``git status`` does not show it either.

    Args:
        root: a directory inside the git working tree; the store, for
            every caller so far.
        paths: what to ask about, relative to ``root``.

    Returns:
        The files, sorted and relative to ``root`` — not to the
        repository's top, which a store nested in a repository is not.

    Raises:
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    prefix = _git_output(root, "rev-parse", "--show-prefix").strip()
    listing = _git_output(root, "status", "--porcelain", "-z",
                          "--untracked-files=all", "--no-renames", "--",
                          *paths)
    # Porcelain names a path from the top of the repository, after two
    # status letters and a space, whatever directory it was asked from.
    return tuple(sorted({entry[3:].removeprefix(prefix)
                         for entry in _names(listing)}))


def committed_files(root: Path, commit: str,
                    paths: Sequence[str]) -> tuple[str, ...]:
    """The files one commit changed under these paths.

    Both sides of a rename, because a commit that carried a move carried
    a deletion as well, and the deletion is what is forgotten.

    Args:
        root: a directory inside the git working tree.
        commit: the commit to read; a store's first commit included.
        paths: what to limit the answer to, relative to ``root``.

    Returns:
        The files, sorted and relative to ``root``.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or ``commit`` is not a commit here.
    """
    return _changed_in(root, commit, paths)


def committed_deletions(root: Path, commit: str,
                        paths: Sequence[str]) -> tuple[str, ...]:
    """The files one commit deleted under these paths.

    The source side of a move among them: whether a name was deleted
    or moved is the caller's to tell, from the other side.

    Args:
        root: a directory inside the git working tree.
        commit: the commit to read.
        paths: what to limit the answer to, relative to ``root``.

    Returns:
        The files, sorted and relative to ``root``.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or ``commit`` is not a commit here.
    """
    return _changed_in(root, commit, paths, "--diff-filter=D")


def _changed_in(root: Path, commit: str, paths: Sequence[str],
                *filters: str) -> tuple[str, ...]:
    """The files one commit changed under these paths, relative to
    ``root`` — which a store nested in a repository is not the top of,
    so ``--relative`` is what keeps the names the store's."""
    listing = _git_output(root, "diff-tree", "-r", "-z", "--root",
                          "--no-commit-id", "--name-only", "--no-renames",
                          "--relative", *filters, commit, "--", *paths)
    return tuple(sorted(set(_names(listing))))


def files_under(root: Path, paths: Sequence[str]) -> tuple[str, ...]:
    """Every file under these paths, tracked or not, that git does not
    ignore.

    ``present_files`` asks the same of a whole tree, keeping a hook's
    environment; this is limited to a pathspec and keeps none.

    Args:
        root: a directory inside the git working tree.
        paths: what to ask about, relative to ``root``.

    Returns:
        The files, sorted and relative to ``root``. A tracked file
        deleted from disk is still here: a commit would carry its
        deletion.

    Raises:
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    listing = _git_output(root, "ls-files", "-z", "--cached", "--others",
                          "--exclude-standard", "--", *paths)
    return tuple(sorted(set(_names(listing))))


def last_commit_date(root: Path, path: str) -> str | None:
    """When git last recorded a change to ``path``.

    Both outcomes are answers rather than failures, and they are
    different answers. A path git holds no commit for — never
    committed, or never there at all — exits 0 with an empty stdout,
    and that is ``None``: nothing ever moved, so there is no date. A
    repository with no commit in it at all exits 128, and that is a
    ``RoadyError``, as everywhere else here that git cannot answer.

    ``--follow`` is never passed. ``task accept`` moves a whole task
    directory with ``git mv``, so without it every file under an
    archived task reads as the date the work was accepted — which is
    exactly the date a caller asking "when did this land?" wants.
    ``--follow`` refuses a directory besides.

    Args:
        root: a directory inside the git working tree to ask, and what
            ``path`` is addressed from. The store is routinely a
            repository of its own, so this is often not the tree being
            worked on.
        path: what to ask about, as git addresses it from ``root``.

    Returns:
        The committer date of the last commit touching ``path``, in
        strict ISO 8601 with that committer's own offset, or ``None``
        when git holds no commit for it.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or the repository holds no commit at all.
    """
    recorded = _git_output(root, "log", "-1", "--format=%cI", "--", path)
    return recorded.strip() or None


def branches(root: Path) -> tuple[str, ...]:
    """Every branch this repository knows, local and remote-tracking.

    Args:
        root: a directory inside any of the working trees. Worktrees
            share one ``.git``, so the answer is the same from each.

    Returns:
        Full ref names — ``refs/heads/main``,
        ``refs/remotes/origin/main`` — in git's order, which is
        alphabetical. Tags and the stash are not branches and are not
        here.

    Raises:
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    listing = _git_output(root, "for-each-ref", "--format=%(refname)",
                          LOCAL_BRANCH_PREFIX, REMOTE_BRANCH_PREFIX)
    return tuple(line.strip() for line in listing.splitlines()
                 if line.strip())


def tree_directories(root: Path, ref: str, prefix: str) -> tuple[str, ...]:
    """Every directory ``ref`` holds below ``prefix``.

    Args:
        root: a directory inside any of the working trees.
        ref: the revision to read, as ``branches`` names it.
        prefix: the path to read below, relative to the repository root.

    Returns:
        Repository-relative paths, nested tiers included. git also
        answers with the directories leading down to ``prefix`` itself,
        and with those alone when ``prefix`` is not in that ref at all —
        so a caller filters by what a name means rather than by how many
        it got.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or ``ref`` does not resolve.
    """
    listing = _git_output(root, "ls-tree", "-r", "-d", "--name-only",
                          "-z", ref, "--", prefix)
    return tuple(name for name in listing.split("\0") if name)


def worktrees(root: Path) -> tuple[Worktree, ...]:
    """Every working tree sharing this repository's ``.git``.

    Args:
        root: a directory inside any of them.

    Returns:
        One record per working tree, the main one first, each naming
        the branch it holds or ``None`` when its head is detached. A
        worktree git has not pruned yet is still listed, so a caller
        that reads files has to expect a directory that is gone.

    Raises:
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    return tuple(Worktree(root=Path(record[_WORKTREE_KEY]),
                          branch=_branch_of(record))
                 for record in _worktree_records(root)
                 if _WORKTREE_KEY in record)


def main_worktree(root: Path) -> Path | None:
    """The main working tree of the repository ``root`` is in.

    git lists it first from every worktree of one repository, nested
    or beside it, so every one of them gets the same answer — which is
    what makes it an anchor several worktrees can agree on.

    Args:
        root: a directory inside any of the repository's working trees.

    Returns:
        The main worktree's directory, or ``None`` when the repository
        is bare and has no main working tree.

    Raises:
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    first = _worktree_records(root)[0]
    if _BARE_KEY in first:
        return None
    return Path(first[_WORKTREE_KEY])


def run_git(root: Path, *arguments: str) -> str:
    """Run one git command that has to succeed, and return its stdout.

    The public form of what every reader here uses privately. It exists
    for the one caller that composes its own commands rather than
    asking a question this module already has a function for:
    ``task/landing.py`` hands the maintainer the exact line it ran, so
    the line and the command have to be one value.

    Args:
        root: a directory inside the git working tree.
        arguments: the command, without the leading ``git``.

    Returns:
        Whatever git printed on stdout.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or git refused — with git's own message.
    """
    return _git_output(root, *arguments)


def is_ancestor(root: Path, earlier: str, later: str) -> bool:
    """Whether [earlier] is reachable from [later].

    The question behind every fast-forward: a merge that only moves a
    pointer is exactly one where the branch being moved is already an
    ancestor of what it is being moved to. Asked before anything is
    written, so that a landing which could not fast-forward is refused
    rather than started.

    Args:
        root: a directory inside the git working tree.
        earlier: the revision that would be left behind.
        later: the revision it would move to.

    Returns:
        True when [earlier] is an ancestor of [later], and when they
        are the same commit.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or a revision does not resolve.
    """
    completed = _git_status(root, "merge-base", "--is-ancestor",
                            earlier, later)
    if completed not in (0, 1):
        raise RoadyError(
            f"git merge-base --is-ancestor {earlier} {later} failed in "
            f"{root}; check both names resolve"
        )
    return completed == 0


def commit_named(root: Path, revision: str) -> Commit | None:
    """The commit [revision] names, or None when it names none.

    "Names none" is an answer here rather than a failure: the revision
    is what somebody typed, and a typo is the case the caller has to
    report in its own words. Peeled to a commit, so a tree or a blob
    named by its hash names none either.

    Args:
        root: a directory inside the git working tree to ask.
        revision: a hash, abbreviated or not, or any name git resolves.

    Returns:
        The commit, with its whole message, or None when the revision
        does not resolve to a commit in this repository.

    Raises:
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    peeled = f"{revision}^{{commit}}"
    found = _git_status(root, "rev-parse", "--verify", "--quiet", peeled)
    if found == _NOT_RESOLVED:
        return None
    listing = _git_output(root, "log", "-1", "-z", "--format=%H%n%B",
                          peeled, "--")
    return _commit(listing.split("\0")[0])


# What ``git rev-parse --verify --quiet`` exits with for a name that
# resolves to nothing. Anything else but 0 is git failing, not answering.
_NOT_RESOLVED = 1


def commits_brought_in(root: Path, commit: str) -> tuple[Commit, ...]:
    """The commit, and for a merge every commit it brought in.

    What a merge put on its first parent's line is the merge and the
    commits of the side it merged, which is where a footer is: the
    merge's own message is git's, and names the branch, not the task.
    For any other commit that line is the commit alone.

    Args:
        root: a directory inside the git working tree to ask.
        commit: the full hash of a commit that resolved here.

    Returns:
        The commits reachable from ``commit`` and not from its first
        parent, newest first; a root commit has no parent, and nothing
        but itself is reachable from it.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or ``commit`` is not a commit here.
    """
    parents = _git_output(root, "log", "-1", "--format=%P", commit,
                          "--").split()
    excluded = [f"^{parents[0]}"] if parents else []
    listing = _git_output(root, "log", "-z", "--format=%H%n%B", commit,
                          *excluded, "--")
    return tuple(_commit(record) for record in listing.split("\0")
                 if record.strip())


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
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    for worktree in worktrees(root):
        if worktree.branch == branch:
            return worktree.root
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
        RoadyError: git is not installed, ``root`` is not a working
            tree, or git is too old to answer where a branch is checked
            out.
    """
    listing = _git_output(root, "for-each-ref",
                          f"--format={_CHECKOUT_FORMAT}", "refs/heads")
    return tuple(_checkout(line) for line in listing.splitlines()
                 if line.strip())


def commit_paths(root: Path, message: str, name: str, email: str,
                 paths: Sequence[str]) -> str | None:
    """Commit what is at these paths, and nothing else.

    **The store is shared.** One board is worked by every worktree at
    once, so between one agent staging its task and committing it
    another agent's task can enter the same index — and a plain
    ``git commit`` writes the whole index, landing somebody else's work
    under a message about this one. Every step here is limited by
    pathspec, so what another agent has staged stays staged and goes
    out in its own commit.

    The staging step exists for untracked files alone: a pathspec
    commit ignores them, and the records an execution writes are
    untracked until this runs. It stages only the paths that are on
    disk, because ``git add`` refuses a pathspec matching nothing —
    which is what the *source* of a move is, once the move has happened.
    The commit names both sides, because a commit naming only the
    destination leaves the deletion behind and the task is then in two
    tiers at once.

    ``git commit`` refuses a pathspec of its own kind: one naming
    nothing it knows. A directory git held nothing of before the move
    is exactly that — its intent-to-add entry left the index with the
    rename, and no commit ever held it — so the pathspec is narrowed to
    the paths git has something to record for. That is what ``status``
    already answers, and dropping a path it says nothing about cannot
    widen what the commit carries.

    Args:
        root: the working tree to commit in.
        message: the whole message, subject and body.
        name: who the commit is authored and committed by.
        email: the address that goes with the name.
        paths: repository-relative paths. A directory takes everything
            under it. Name both sides of a move.

    Returns:
        The hash of the commit, or None when these paths had nothing to
        commit — which is an answer, not a failure: a transition run
        twice is a no-op the second time.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or git refused the commit. What was staged is left
            staged.
    """
    changed = [path for path in paths
               if _git_output(root, "status", "--porcelain", "--",
                              path).strip()]
    if not changed:
        return None
    on_disk = [path for path in changed if (root / path).exists()]
    if on_disk:
        _git_output(root, "add", "--", *on_disk)
    _git_output(root, "commit", "--quiet", "--message", message,
                "--", *changed,
                environment={"GIT_AUTHOR_NAME": name,
                             "GIT_AUTHOR_EMAIL": email,
                             "GIT_COMMITTER_NAME": name,
                             "GIT_COMMITTER_EMAIL": email})
    return _git_output(root, "rev-parse", "HEAD").strip()


# What ``git worktree list --porcelain`` calls the lines this reads.
_WORKTREE_KEY = "worktree"
_BRANCH_KEY = "branch"
_BARE_KEY = "bare"


def _worktree_records(root: Path) -> tuple[dict[str, str], ...]:
    """``git worktree list --porcelain`` as one mapping per worktree.

    Records are separated by a blank line, and every line is a key with
    an optional value: ``worktree <path>``, ``HEAD <sha>``, ``branch
    <ref>``, or a bare word — ``detached``, ``bare``, ``prunable``. The
    bare words map to ``""``, so a reader asks for the key it wants and
    never has to know the whole vocabulary.
    """
    listing = _git_output(root, "worktree", "list", "--porcelain")
    records: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in listing.splitlines():
        if not line.strip():
            records.append(current)
            current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value.strip()
    records.append(current)
    return tuple(record for record in records if record)


def _branch_of(record: dict[str, str]) -> str | None:
    """The branch a worktree record names, without ``refs/heads/``.

    A detached worktree carries no ``branch`` line at all, which is why
    this answers ``None`` rather than the empty string.
    """
    ref = record.get(_BRANCH_KEY)
    if not ref:
        return None
    return ref[len(LOCAL_BRANCH_PREFIX):] if ref.startswith(
        LOCAL_BRANCH_PREFIX) else ref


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


def _git_status(root: Path, *arguments: str) -> int:
    """Run one git command whose answer *is* its exit code.

    The module's rule is that an exit code is never an answer, and
    ``merge-base --is-ancestor`` is the exception that proves it: it
    prints nothing and says yes with 0 and no with 1. Kept beside
    ``_git_output`` rather than folded into it, so the rule stays
    visible and the exception stays one function.
    """
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), *arguments],
            capture_output=True, text=True, check=False,
            env=_environment(),
        )
    except FileNotFoundError as error:
        raise RoadyError(
            "git is required to read what this repository holds; "
            "install it and try again"
        ) from error
    return completed.returncode


def _git_output(root: Path, *arguments: str,
                environment: dict[str, str] | None = None,
                inherit_hook: bool = False) -> str:
    """Run one git command that has to succeed, and return its stdout.

    ``environment`` is added to this process's, and wins over it. Only
    the writer that commits as somebody else passes one: an identity
    given as ``-c user.name`` loses to a ``GIT_AUTHOR_NAME`` already in
    the environment, which is exactly the case inside a git hook.

    ``inherit_hook`` keeps the variables naming a hook's repository;
    see the module docstring for the one reader that passes it.
    """
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), *arguments],
            capture_output=True, text=True, check=False,
            env=_environment(environment or {}, inherit_hook),
        )
    except FileNotFoundError as error:
        raise RoadyError(
            "git is required to read what this repository holds; "
            "install it and try again"
        ) from error
    if completed.returncode != 0:
        raise RoadyError(
            f"git {' '.join(arguments)} failed in {root}: "
            f"{completed.stderr.strip()}"
        )
    return completed.stdout


def _environment(added: dict[str, str] | None = None,
                 inherit_hook: bool = False) -> dict[str, str]:
    """This process's environment for one git call, plus ``added``.

    Without ``inherit_hook`` the call is answered by the tree its
    ``-C`` names and by no repository a hook was started for.
    """
    inherited = {name: value for name, value in os.environ.items()
                 if inherit_hook or name not in HOOK_VARIABLES}
    return {**inherited, **(added or {})}
