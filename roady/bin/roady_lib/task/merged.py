"""Accepting a reviewed task whose work ``main`` already holds.

The other way of accepting lands a branch. This one has nothing to
land: the work reached ``main`` first — merged by hand, or by an
accept that stopped after its merge — and what is left is the record.
So it writes the store and nothing else. **It never merges, switches,
deletes a branch, or reads where a branch would land**; every refusal
``landing.py`` makes is about a move this path does not make.

**The work has to be shown to be on ``main``, not asserted.** It is
taken when ``HEAD`` has nothing ahead of ``main`` and ``--sha`` is
given. Each ``--sha`` reads as ``<repo>@<commit>``; at least one has to
name the repository this was run in, and every one that does has to be
a commit ``main`` contains. That repository is the only one that can be
asked — a store's sibling or a stored path would be a guess — so the
entries naming another repository are recorded as typed, unverified,
as ``--sha`` always has been.

What is recorded is what was typed, not a resolved hash: the landing
path records ``--sha`` verbatim, and two spellings of one field would
be two things to keep true.

``read`` is the only git reader here. ``refusals`` and ``plan`` are
functions of what it returns, so every rule is tested with no git, as
``accept.py`` keeps them; ``perform`` is the one writer, and it writes
the store.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from ..configuration import Identity
from ..repository import Commit, commit_named, is_ancestor, repository_name
from ..roadmap.model import FINISHED_STATUS, Roadmap, Task
from . import transition
from .accept import (
    ACCEPTS_FROM,
    MAIN_BRANCH,
    closed_by_a_commit,
    recorded_message,
)
from .refusal import Refusal

# What separates the repository from the commit in a ``--sha`` entry.
# Split at the last one: a repository directory may hold an ``@``, and
# a revision this path accepts is a hash or a name, which does not.
REPOSITORY_SEPARATOR = "@"


@dataclass(frozen=True)
class NamedCommit:
    """One ``--sha`` entry naming this repository, and what git says.

    ``commit`` is None when the revision resolves to nothing here.
    """

    entry: str
    commit: Commit | None
    on_main: bool


@dataclass(frozen=True)
class MergedWork:
    """Every ``--sha`` entry, sorted by what can be said about it."""

    repository: str
    entries: tuple[str, ...]
    malformed: tuple[str, ...]
    own: tuple[NamedCommit, ...]


@dataclass(frozen=True)
class MergedAcceptance:
    """The transition to make, and the work it records."""

    change: transition.Transition
    work: tuple[str, ...]
    closed_by_a_commit: bool


def split_entry(entry: str) -> tuple[str, str] | None:
    """The repository and the revision, or None for a malformed entry.

    Args:
        entry: one ``--sha`` value, as typed.

    Returns:
        The two halves, neither empty, or None when there is no
        separator or a half is missing.
    """
    repository, separator, revision = entry.rpartition(
        REPOSITORY_SEPARATOR)
    if not separator or not repository or not revision:
        return None
    return repository, revision


def read(root: Path, entries: Sequence[str]) -> MergedWork:
    """Ask this repository about every entry that names it.

    Args:
        root: the working tree accepting was run in.
        entries: the ``--sha`` values, as typed.

    Returns:
        What the rules below are a function of.

    Raises:
        RoadyError: git is not installed, ``root`` is not a working
            tree, or ``main`` does not resolve there.
    """
    repository = repository_name(root)
    malformed = []
    own = []
    for entry in entries:
        split = split_entry(entry)
        if split is None:
            malformed.append(entry)
        elif split[0] == repository:
            own.append(_named_commit(root, entry, split[1]))
    return MergedWork(repository=repository, entries=tuple(entries),
                      malformed=tuple(malformed), own=tuple(own))


def _named_commit(root: Path, entry: str, revision: str) -> NamedCommit:
    """One entry of this repository: its commit, and whether main has it.

    ``is_ancestor`` is asked only of a commit that resolved, because it
    raises on one that does not — and a typo is a refusal, not an error.
    """
    commit = commit_named(root, revision)
    on_main = (commit is not None
               and is_ancestor(root, commit.hash, MAIN_BRANCH))
    return NamedCommit(entry=entry, commit=commit, on_main=on_main)


def refusals(task: Task, work: MergedWork) -> tuple[Refusal, ...]:
    """Every reason this work cannot be recorded, not just the first.

    No refusal about the working tree, the branch ``HEAD`` is on, or
    where a branch would land: those exist because landing merges,
    switches and deletes, and this path does none of it.

    Args:
        task: the task the id resolved to.
        work: what this repository says about the ``--sha`` entries.

    Returns:
        The refusals that apply. Empty means the record can be written.
    """
    found = []
    if task.status != ACCEPTS_FROM:
        found.append(Refusal(
            f"{task.id} is {task.status}, not {ACCEPTS_FROM}"))
    if work.malformed:
        found.append(Refusal(
            "--sha takes <repo>@<commit>", work.malformed))
    if not work.own and not work.malformed:
        found.append(_none_names_this_repository(work.repository))
    found.extend(_unverified(work))
    return tuple(found)


def _none_names_this_repository(repository: str) -> Refusal:
    return Refusal(
        f"no --sha names a commit of {repository}",
        (f"{MAIN_BRANCH} holds the work only if this repository's "
         f"commit says so; name it: --sha {repository}@<commit>",))


def _unverified(work: MergedWork) -> tuple[Refusal, ...]:
    """The entries of this repository that name no commit main holds."""
    found = []
    for named in work.own:
        if named.commit is None:
            found.append(Refusal(
                f"{named.entry} names no commit of {work.repository}"))
        elif not named.on_main:
            found.append(Refusal(
                f"{named.entry} is not on {MAIN_BRANCH}",
                ("this records work main already holds; land the "
                 "branch first, or accept from it",)))
    return tuple(found)


def plan(roadmap: Roadmap, task: Task,
         work: MergedWork) -> MergedAcceptance:
    """What recording this task's work would do. Nothing is written.

    Args:
        roadmap: the loaded roadmap the task was found in.
        task: a task that :func:`refusals` had nothing to say about.
        work: what this repository says about the ``--sha`` entries.

    Returns:
        The transition to ``done``, and the entries to record.
    """
    commits = [named.commit for named in work.own
               if named.commit is not None]
    return MergedAcceptance(
        change=transition.plan(roadmap, task, FINISHED_STATUS),
        work=work.entries,
        closed_by_a_commit=closed_by_a_commit(task.id, commits),
    )


def perform(roadmap: Roadmap, acceptance: MergedAcceptance,
            identity: Identity) -> str | None:
    """Record the transition in the store: the one write this path makes.

    The message is a landing accept's, so every accept greps the same.

    Args:
        roadmap: the loaded roadmap, in the store to write in.
        acceptance: the transition to make.
        identity: who the store's commits are made by.

    Returns:
        The hash of the commit written, or None when there was nothing
        to commit.

    Raises:
        TaskError: the metadata file does not hold one status line.
        RoadyError: git refused the move or the commit.
    """
    change = acceptance.change
    return transition.perform(
        roadmap, change, identity,
        recorded_message(change.task_id, change.title, acceptance.work))
