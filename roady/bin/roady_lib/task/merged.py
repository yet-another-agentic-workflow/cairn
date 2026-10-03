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

**This repository's commit is named by its hash.** What is recorded is
what was typed, not a resolved hash: the landing path records ``--sha``
verbatim, and two spellings of one field would be two things to keep
true. So what is typed has to stay true: ``main``, ``HEAD~1`` or a tag
resolve today to a commit main holds, and the record would name
whatever they point at next week. A hash prefix of at least seven
characters, which the resolved commit's hash begins with, is the only
spelling that cannot move.

``read`` is the only git reader here. ``refusals`` and ``plan`` are
functions of what it returns, so every rule is tested with no git, as
``accept.py`` keeps them; ``perform`` is the one writer, and it writes
the store.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from ..configuration import Identity
from ..repository import (
    ABBREVIATED_HASH,
    Commit,
    commit_named,
    commits_brought_in,
    is_ancestor,
    repository_name,
)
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
# Split at the last one that is not git's own ``@{``: a repository
# directory may hold an ``@``, a hash does not, and ``HEAD@{1}`` is one
# revision, so it is refused for what it is rather than read as a
# repository called ``work@HEAD``.
REPOSITORY_SEPARATOR = "@"
REVISION_SUFFIX = "{"

# The one spelling of this repository's commit that cannot move: a hex
# hash, as long as the prefix a line of output prints, or longer.
COMMIT_HASH = re.compile(rf"[0-9a-fA-F]{{{ABBREVIATED_HASH},}}")


@dataclass(frozen=True)
class NamedCommit:
    """One ``--sha`` entry naming this repository, and what git says.

    ``commit`` is None when the revision resolves to nothing here.
    ``brought_in`` is that commit and, for a merge, the commits it
    merged: where the footer this path cross-checks is.
    """

    entry: str
    revision: str
    commit: Commit | None
    on_main: bool
    brought_in: tuple[Commit, ...] = ()

    @property
    def named_by_hash(self) -> bool:
        """Whether the revision is a hash of the commit it resolved to.

        A hex string can still be a branch or a tag's name, and git
        prefers the ref; so the resolved commit's hash has to begin
        with it, not only look like one.
        """
        if not COMMIT_HASH.fullmatch(self.revision):
            return False
        return (self.commit is None
                or self.commit.hash.startswith(self.revision.lower()))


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
    index = entry.rfind(REPOSITORY_SEPARATOR)
    while index != -1 and entry.startswith(REVISION_SUFFIX, index + 1):
        index = entry.rfind(REPOSITORY_SEPARATOR, 0, index)
    repository, revision = entry[:index], entry[index + 1:]
    if index == -1 or not repository or not revision:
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

    ``is_ancestor`` and ``commits_brought_in`` are asked only of a
    commit that resolved, because they raise on one that does not — and
    a typo is a refusal, not an error.
    """
    commit = commit_named(root, revision)
    if commit is None:
        return NamedCommit(entry=entry, revision=revision, commit=None,
                           on_main=False)
    return NamedCommit(
        entry=entry, revision=revision, commit=commit,
        on_main=is_ancestor(root, commit.hash, MAIN_BRANCH),
        brought_in=commits_brought_in(root, commit.hash))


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
         f"commit says so; name it: --sha {repository}@<hash>",))


def _unverified(work: MergedWork) -> tuple[Refusal, ...]:
    """The entries of this repository that name no commit main holds,
    or name one by a spelling that could later name another."""
    found = []
    for named in work.own:
        if not named.named_by_hash:
            found.append(_not_a_hash(named, work.repository))
        elif named.commit is None:
            found.append(Refusal(
                f"{named.entry} names no commit of {work.repository}"))
        elif not named.on_main:
            found.append(Refusal(
                f"{named.entry} is not on {MAIN_BRANCH}",
                ("this records work main already holds; land the "
                 "branch first, or accept from it",)))
    return tuple(found)


def _not_a_hash(named: NamedCommit, repository: str) -> Refusal:
    return Refusal(
        f"{named.entry} does not name a commit of {repository} by its "
        f"hash",
        (f"a branch, a tag or HEAD names another commit once it moves, "
         f"and the record keeps what was typed; name the commit by its "
         f"hash, {ABBREVIATED_HASH} characters or more: "
         f"--sha {repository}@<hash>",))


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
    commits = [commit for named in work.own for commit in named.brought_in]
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
