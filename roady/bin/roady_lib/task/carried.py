"""What a store write carried into its commit, and what it left out.

Each command writing the store commits a different subset of what it
wrote — ``task new`` both of its files, ``task place`` the lists and the
field it changed, a transition the task's whole directory, ``task
organize`` nothing — and one of those states is left on purpose: a
prepared plan waits uncommitted for the maintainer's read. A command
that says nothing about which leaves a reader unable to tell that gate
from a forgotten write. So every writer says both halves, and this is
where they are worked out.

**Both halves are read back from git, never predicted.** "Carried" is
the files the commit changed, a deletion named as one; "left" is what
``git status`` still shows for the paths the command wrote and the
task's directory, which a command committing less than that directory
leaves edits in. A report built from what the command meant to commit
would print the same line whether the staging worked or not, and a
staging that regressed is exactly what it has to show.

**What commits a left file is the task's next transition**, because
every transition commits the task's whole directory
(``transition.NEXT_TRANSITION``). A file outside the directory — a
milestone list — no transition ever carries, and a finished task has no
next transition, so both answer that no roady command commits it.

Everything here is a function of what the caller read. It refuses to
read, write, stage or commit anything itself, so every rule is tested
with no git repository, as ``accept.refusals`` is.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from ..roadmap.loading import TASK_META_FILE
from .transition import Transition, next_command


@dataclass(frozen=True)
class Left:
    """One path a write left uncommitted, and what commits it.

    ``committer`` is None where no roady command does; ``pathspec`` is
    then what a ``git commit`` by hand has to name.
    """

    path: str
    committer: str | None
    pathspec: tuple[str, ...]


@dataclass(frozen=True)
class Account:
    """What one store commit carried, and what the write left beside it.

    ``carried`` names a file inside the task's directory by its name
    there, each once — both sides of a move are one name — and any
    other file by its path in the store. A name the commit deleted
    carries :data:`DELETED`.
    """

    carried: tuple[str, ...]
    left: tuple[Left, ...]


# What a carried name says when the commit took the file away. A
# deletion is carried as surely as an edit, and a bare name would read
# as a file the commit holds.
DELETED = " (deleted)"


def account(directories: Sequence[str], committed: Sequence[str],
            deleted: Sequence[str], uncommitted: Sequence[str],
            task_id: str, status: str) -> Account:
    """Both halves of one write, from the readings of git.

    Args:
        directories: the task's directory in every tier, relative to
            the store.
        committed: the files the commit changed under the paths written.
        deleted: those of them it deleted.
        uncommitted: the files ``git status`` still shows where the
            write could leave one.
        task_id: the task the write was about.
        status: its status once the write is done.

    Returns:
        The account the command prints.
    """
    return Account(carried=carried_names(directories, committed, deleted),
                   left=left_behind(directories, uncommitted, task_id,
                                    status))


def carried_names(directories: Sequence[str], files: Sequence[str],
                  deleted: Sequence[str] = ()) -> tuple[str, ...]:
    """The files a commit holds, as a reader names them.

    The task's own files first, by their names inside its directory, so
    a move's two sides read as one file each; then anything else, by
    its path in the store. A name is marked deleted when every file
    behind it is — so a move, deleting one side and adding the other,
    is not, and a rename inside the directory reads as git's
    ``--no-renames`` reports it: the old name deleted, the new one
    carried.
    """
    gone = set(deleted)
    inside: dict[str, bool] = {}
    outside: dict[str, bool] = {}
    for file in files:
        name = _name_inside(file, directories)
        names, key = (outside, file) if name is None else (inside, name)
        names[key] = names.get(key, True) and file in gone
    return tuple(f"{name}{DELETED if names[name] else ''}"
                 for names in (inside, outside) for name in sorted(names))


def left_behind(directories: Sequence[str], files: Sequence[str],
                task_id: str, status: str) -> tuple[Left, ...]:
    """Every file left uncommitted, with what commits each one."""
    command = next_command(task_id, status)
    return tuple(
        Left(file, command if _name_inside(file, directories) else None,
             (file,))
        for file in sorted(set(files)))


def left_by_a_move(source: str, destination: str,
                   uncommitted: Sequence[str], task_id: str,
                   status: str) -> Left | None:
    """The move ``task organize`` staged, while git still shows it.

    One entry for the whole directory rather than one per file: what is
    left is the move, and its sides are what commits it — those git
    shows anything under, as ``commit_paths`` narrows its own: ``git
    commit`` refuses a pathspec naming nothing it knows, and the source
    of a directory no commit ever held is exactly that.

    Args:
        source: where the directory was, relative to the store.
        destination: where it is now.
        uncommitted: the files ``git status`` shows under either side.
        task_id: the task moved.
        status: its status, which chose the tier.

    Returns:
        What is left, or None when git shows nothing left of the move.
    """
    sides = tuple(side for side in (source, destination)
                  if any(file.startswith(f"{side}/")
                         for file in uncommitted))
    if not sides:
        return None
    return Left(f"{destination}/", next_command(task_id, status), sides)


def would_carry(change: Transition, present: Sequence[str],
                uncommitted: Sequence[str],
                missing: Sequence[str] = ()) -> tuple[str, ...]:
    """The files a transition's commit would hold, before it is made.

    What is uncommitted under its paths now, every file of the
    directory when the transition moves it, and the metadata when the
    status changes — which is everything the write touches and nothing
    it does not.

    Args:
        change: the transition a dry run rehearses.
        present: the files under the transition's source, tracked or
            not, that git does not ignore.
        uncommitted: the files ``git status`` shows under its paths.
        missing: those of either that are not on disk, which the
            commit would carry as deletions.

    Returns:
        The names, as :func:`carried_names` gives them.
    """
    files = list(uncommitted)
    if change.moves:
        files.extend(present)
    if change.changes_status:
        files.append(f"{change.source}/{TASK_META_FILE}")
    return carried_names(change.paths, files, missing)


def _name_inside(file: str, directories: Sequence[str]) -> str | None:
    """The file's name inside the task's directory, or None outside it."""
    for directory in directories:
        if file.startswith(f"{directory}/"):
            return file[len(directory) + 1:]
    return None
