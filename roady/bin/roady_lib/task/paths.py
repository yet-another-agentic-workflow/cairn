"""Where a task sits, and where its path is still written out.

A task is referenced by its id and never by its path, because a task
moves between tiers twice in its life while its id never changes
(``doc/roadmap/00-RULES.md``). Two functions serve that rule:
``task_directory`` replaces the path a reference would have spelled out,
and ``path_references`` finds the ones still spelled out.

The scan is a pure function over a list of files, so its matching rules
are testable against a fixture tree with no git and no repository
involved.

What an id looks like belongs to ``ids.py``, which is the module that
allocates one; this one only has to recognise it in a path.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from ..roadmap.loading import load_roadmap
from .errors import TaskError
from .ids import TASK_ID
from .tiers import ARCHIVE_TIER, NESTED_TIERS

# The one file allowed to name a task by its path: it carries the rule
# forbidding it, and a rule has to be able to show what it forbids.
EXEMPT = ("doc/roadmap/00-RULES.md",)

# A tier segment between the task directory and the id, because most
# tasks now sit in one and a reference to a tiered path is the same
# mistake as a reference to a flat one.
_TIER = "|".join(re.escape(tier) for tier in NESTED_TIERS)


@dataclass(frozen=True)
class Reference:
    """One place where a task is named by its directory."""

    file: str
    line: int
    task_id: str


def task_directory(task_id: str, roadmap_root: Path, root: Path) -> str:
    """Where the task with this id sits.

    Args:
        task_id: the id, in any case; ``f048`` finds ``F048``.
        roadmap_root: the roadmap directory to look in.
        root: the repository the answer is named relative to.

    Returns:
        The task's directory relative to the repository root, or an
        absolute path when the roadmap is not inside this repository.

    Raises:
        TaskError: no task in that roadmap carries the id.
        RoadmapError: the roadmap itself could not be read.
    """
    roadmap = load_roadmap(roadmap_root)
    task = roadmap.task(task_id)
    if task is None:
        raise TaskError(f"no task with id '{task_id}' in "
                        f"{repository_relative(root, roadmap_root)}")
    return repository_relative(root, roadmap_root / task.path)


def path_references(root: Path, files: Sequence[Path],
                    prefix: str) -> tuple[Reference, ...]:
    """Find every place a task is named by its path instead of its id.

    Args:
        root: the directory ``files`` are relative to.
        files: the files to read.
        prefix: the task directory, relative to ``root``.

    Returns:
        One reference per match, in the order the files came in, whether
        the path names a tier or not. Files in the archive tier are not
        scanned — a finished task is the record of what was true when it
        was written — and neither is the file the rule lives in.
    """
    pattern = re.compile(
        rf"{re.escape(prefix)}/(?:(?:{_TIER})/)?({TASK_ID})")
    found: list[Reference] = []
    for file in files:
        name = file.as_posix()
        if not _is_scanned(name, prefix):
            continue
        for number, line in enumerate(_lines(root / file), start=1):
            found.extend(Reference(name, number, match.group(1))
                         for match in pattern.finditer(line))
    return tuple(found)


def repository_relative(root: Path | None, path: Path) -> str:
    """``path`` as ``root`` names it: POSIX, and without the root.

    A path outside the repository keeps its absolute form, because a
    shortened one would resolve somewhere else. ``root`` is None when
    the command was run from inside a store, where there is no
    repository to name anything relative to and everything is outside.

    Normalised first, because ``relative_to`` is lexical. A store
    declared ``../roadmap`` arrives as ``<root>/../roadmap``, whose
    prefix *is* the root, so the unnormalised form is stripped down to
    ``../roadmap/...`` — a path that reads like the repository's own and
    resolves only from the root, which is not where anyone stands.
    Symlinks are left alone: ``normpath`` and not ``resolve``, so a
    worktree keeps the name it was reached by.
    """
    absolute = Path(os.path.normpath(path))
    if root is None:
        return absolute.as_posix()
    try:
        return absolute.relative_to(root).as_posix()
    except ValueError:
        return absolute.as_posix()


def _is_scanned(name: str, prefix: str) -> bool:
    """Everything but the archive tier and the file carrying the rule.

    The boundary is the archive rather than the whole task directory
    because a living task is text someone still edits, while a finished
    one holds recorded output — a grep transcript, what ``task path``
    answered that day — and rewriting that would falsify it.
    """
    archive = f"{prefix}/{ARCHIVE_TIER}/"
    return not name.startswith(archive) and name not in EXEMPT


def _lines(path: Path) -> tuple[str, ...]:
    """The file's lines, or none when there are none to read.

    Eleven files here are not UTF-8, and a path listed a moment ago can
    be gone by the time it is opened — a checkout landing mid-scan.
    Neither can hold a finding, and neither should stop the scan.
    """
    try:
        return tuple(path.read_text(encoding="utf-8").splitlines())
    except (OSError, UnicodeDecodeError):
        return ()
