"""What a task id is, who has claimed one, and which one is free next.

An id is permanent identity, so choosing one is a question about
everything that exists anywhere — every branch this repository knows and
every working tree that shares its ``.git``. Three worktrees are driven
in parallel here, and a task created in one and not yet committed is in
no ref at all: the filesystem scan is the only source that finds it, and
that window is exactly where a collision opens.

**A branch checked out in a worktree is read from that working tree and
not from its commit.** This is forced rather than preferred. If both were
read, an agent clearing a collision by renaming its directory would
still be reported against its own last commit, and the finding would
block the commit that clears it. Reading the working tree is also the
more truthful answer: it is what that branch commits next.

``sweep`` is the only reader here. Everything under it is a function of
the claims it returns, so both rules are tested against a list of
``Claim`` with no git repository involved. The two consumers take
different slices, which is what ``kind`` is for:

    next_free   every claim, remote-tracking refs included. A filter
                that over-returns is safe — a stale remote ref can only
                push the next id up, never down.
    conflicts   working trees and local branches only. A remote-tracking
                ref names a directory nobody here can rename, so
                reporting it would be a finding with no fix.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable, Iterator, Sequence

from ..repository import (
    LOCAL_BRANCH_PREFIX,
    REMOTE_BRANCH_PREFIX,
    Worktree,
    branches,
    tree_directories,
    worktrees,
)
from ..roadmap.model import natural_key

# A task id: one letter for the kind, then a number. Deliberately
# broader than the kinds schema.yml defines, so a sixth kind needs no
# change here. A false positive would be a directory under the task
# directory naming something that is not a task, which cannot exist.
_KIND = r"[A-Z]"
_NUMBER = r"[0-9]+"
TASK_ID = rf"{_KIND}{_NUMBER}"

# The rest of a task directory's name: lower case words and digits,
# joined by single hyphens.
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"

# How wide a number is written. Every id in this roadmap is three digits;
# past 999 the format widens, and no id is ever reused to avoid that.
ID_DIGITS = 3

# Where a claim was read from.
WORKING_TREE = "working-tree"
BRANCH = "branch"
REMOTE = "remote"

# What each kind is called in a line of output. A bare directory name
# and a branch name can be the same word here, so a finding spells out
# which of the two it means.
KIND_NAMES = {
    WORKING_TREE: "working tree",
    BRANCH: "branch",
    REMOTE: "remote",
}

# The kinds a conflict is reported over: the ones holding a directory
# somebody here can rename.
RENAMEABLE_KINDS = (WORKING_TREE, BRANCH)

_ID = re.compile(rf"^({_KIND})({_NUMBER})$")
_DIRECTORY_NAME = re.compile(rf"^({TASK_ID})(?:-|$)")
_SLUG_ONLY = re.compile(rf"^{SLUG}$")


@dataclass(frozen=True)
class Source:
    """One place task directories were read from.

    ``name`` is the worktree's own directory name, or the full ref name —
    whichever a reader would use to go and look.
    """

    name: str
    kind: str


@dataclass(frozen=True)
class Claim:
    """One task id, claimed by one directory in one source."""

    task_id: str
    name: str
    source: str
    kind: str


@dataclass(frozen=True)
class Sweep:
    """What the sweep read, and what those sources claim.

    The sources are carried beside the claims rather than counted out of
    them: a working tree holding no task directory claims nothing, and
    deriving the tally from the claims would drop it — a sweep that saw
    one checkout would then be indistinguishable from a full one.
    """

    sources: tuple[Source, ...]
    claims: tuple[Claim, ...]

    def counted(self, *kinds: str) -> int:
        """How many sources of these kinds were read."""
        return sum(1 for source in self.sources if source.kind in kinds)

    @property
    def claimed_ids(self) -> tuple[str, ...]:
        """Every id claimed anywhere, once each, in id order."""
        found = {claim.task_id for claim in self.claims}
        return tuple(sorted(found, key=natural_key))


@dataclass(frozen=True)
class Conflict:
    """One id claimed by more than one directory.

    One claim per **name**, and not per source. A committed task is
    claimed by every working tree and every branch that carries it —
    eight sources here for one directory — and listing all of them
    buries the one name that is the odd one out. Of the claims on one
    name, the one kept is a working tree's where any of them is, because
    that is where the directory can be renamed.
    """

    task_id: str
    claims: tuple[Claim, ...]


def sweep(root: Path, tasks_prefix: str,
          claimed_by: Callable[[str], str | None] | None = None) -> Sweep:
    """Read every task id claimed anywhere in one repository.

    The repository is the **store's**, which is where tasks are
    committed; where the store sits inside the repository being worked
    on the two are the same tree. ``task/cli.py``'s ``store_sweep`` is
    what resolves that, and the reason it is not resolved here is that
    this module knows nothing about a configuration.

    Args:
        root: a directory inside any of that repository's working trees.
        tasks_prefix: the task directory relative to a working tree's
            root, as ``tasks`` or ``doc/roadmap/tasks``.
        claimed_by: what a directory name claims, or None for a task
            id (:func:`task_id_in`). The RFC group sweeps its own
            directory with its own pattern; the reading is the same.

    Returns:
        Every source that was read, and every claim they make. A
        committed task is found twice — once in its branch, once in the
        working tree holding that branch — so the sources are a union
        and not a sequence.

    Raises:
        RoadyError: git is not installed, or ``root`` is not a working
            tree.
    """
    claim = claimed_by or task_id_in
    sources: list[Source] = []
    claims: list[Claim] = []
    covered: set[str] = set()
    for worktree in worktrees(root):
        if not worktree.root.is_dir():
            continue
        sources.append(Source(worktree.root.name, WORKING_TREE))
        claims.extend(_working_tree_claims(worktree, tasks_prefix, claim))
        if worktree.branch is not None:
            covered.add(f"{LOCAL_BRANCH_PREFIX}{worktree.branch}")
    for ref in branches(root):
        if ref in covered:
            continue
        kind = _kind_of(ref)
        sources.append(Source(ref, kind))
        claims.extend(_ref_claims(root, ref, tasks_prefix, kind, claim))
    return Sweep(tuple(sources), tuple(claims))


def next_free(claims: Sequence[Claim], prefix: str) -> str:
    """The id a task of this type would get.

    One past the highest, and not the lowest unused number. An id is
    permanent identity: filling a gap left by a directory that was
    renamed or removed makes one id mean two different tasks in the
    history, and ``git log --follow`` then walks from one into the other.

    Args:
        claims: every claim the sweep found. Remote-tracking refs
            belong here — a stale one can only push the answer up.
        prefix: the kind letter, as ``schema.yml`` declares it.

    Returns:
        The next id of that kind, three digits wide. A kind nothing has
        claimed yet starts at ``001``.
    """
    claimed = _numbers_of(claims, prefix)
    highest = max(claimed, default=0)
    return format_id(prefix, highest + 1)


def conflicts(claims: Sequence[Claim]) -> tuple[Conflict, ...]:
    """Every id that two directories claim, in id order.

    One directory name reported by several sources is one task found
    several times, which is the normal case and not a finding. Two names
    for one id is the defect.

    Args:
        claims: every claim the sweep found. The ones naming a
            remote-tracking ref are skipped here: nobody can rename a
            directory inside someone else's push, so it would be a
            finding with no fix.

    Returns:
        One :class:`Conflict` per id claimed twice, each naming every
        directory once.
    """
    grouped: dict[str, dict[str, Claim]] = {}
    for claim in claims:
        if claim.kind in RENAMEABLE_KINDS:
            by_name = grouped.setdefault(claim.task_id, {})
            by_name[claim.name] = _kept(by_name.get(claim.name), claim)
    found = [Conflict(task_id, tuple(by_name.values()))
             for task_id, by_name in grouped.items()
             if len(by_name) > 1]
    return tuple(sorted(found,
                        key=lambda conflict: natural_key(conflict.task_id)))


def parse_id(task_id: str) -> tuple[str, int] | None:
    """A task id split into its kind and its number, or None.

    Args:
        task_id: an id as a directory or a metadata file spells it.

    Returns:
        ``("F", 73)`` for ``F073``, or None when the text is not an id.
        The number loses its padding, which is what makes ``F073`` and a
        four-digit ``F1000`` comparable.
    """
    found = _ID.match(task_id.strip())
    if found is None:
        return None
    return found.group(1), int(found.group(2))


def format_id(prefix: str, number: int) -> str:
    """A kind and a number as an id, padded to the width in use."""
    return f"{prefix}{number:0{ID_DIGITS}d}"


def task_id_in(name: str) -> str | None:
    """The id a directory name claims, or None when it claims none.

    Args:
        name: one directory name — a task's ``<id>-<slug>``, or a tier's
            ``backlog``, or anything else found on the way down.
    """
    found = _DIRECTORY_NAME.match(name)
    return found.group(1) if found else None


def is_slug(text: str) -> bool:
    """Is this a task directory's slug?"""
    return _SLUG_ONLY.match(text) is not None


def _working_tree_claims(worktree: Worktree, tasks_prefix: str,
                         claim: Callable[[str], str | None]
                         ) -> tuple[Claim, ...]:
    """What one working tree's files claim, committed or not."""
    return _claims(_directory_names(worktree.root / tasks_prefix),
                   worktree.root.name, WORKING_TREE, claim)


def _ref_claims(root: Path, ref: str, tasks_prefix: str, kind: str,
                claim: Callable[[str], str | None]) -> tuple[Claim, ...]:
    """What one ref's tree claims, whoever has it checked out."""
    held = tree_directories(root, ref, tasks_prefix)
    names = (PurePosixPath(path).name for path in held)
    return _claims(names, ref, kind, claim)


def _claims(names: Iterable[str], source: str, kind: str,
            claim: Callable[[str], str | None]) -> tuple[Claim, ...]:
    """The names that claim an id, as claims on those ids."""
    found = ((claim(name), name) for name in names)
    return tuple(Claim(task_id, name, source, kind)
                 for task_id, name in found if task_id is not None)


def _directory_names(tasks_root: Path) -> Iterator[str]:
    """Every directory name below ``tasks_root``, tiers included.

    A path that is not there yields nothing, which covers a branch whose
    roadmap has no task directory at all.
    """
    for _, directories, _ in os.walk(tasks_root):
        yield from directories


def _kind_of(ref: str) -> str:
    """Whether this ref is one somebody here can move."""
    return REMOTE if ref.startswith(REMOTE_BRANCH_PREFIX) else BRANCH


def _kept(existing: Claim | None, candidate: Claim) -> Claim:
    """Which of two claims on one directory name a finding should name.

    The first one read, unless a later one is in a working tree and it is
    not: a directory can be renamed where it sits on disk, while a branch
    nobody has checked out has to be checked out first.
    """
    if existing is None:
        return candidate
    if existing.kind != WORKING_TREE and candidate.kind == WORKING_TREE:
        return candidate
    return existing


def _numbers_of(claims: Sequence[Claim], prefix: str) -> tuple[int, ...]:
    """Every number claimed under one kind; anything else is not it."""
    found = []
    for claim in claims:
        parsed = parse_id(claim.task_id)
        if parsed is None:
            continue
        claimed_prefix, number = parsed
        if claimed_prefix == prefix:
            found.append(number)
    return tuple(found)
