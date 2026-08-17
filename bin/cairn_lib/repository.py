"""Where this repository is, and what it holds.

Two groups need the same answer to "where is the root?" — the roadmap
group, which hangs ``doc/roadmap/`` off it, and the task group, which
reports findings relative to it. One expression, one place.

``tracked_files`` is the honest answer to "what does the repository
hold": git already knows, and its answer excludes what is generated.

``move_tracked`` is the one function here that writes, and it writes
through git rather than around it — a rename git has staged is a rename
in ``git status`` and follows the file in ``git log --follow``. Every
other reader in this tool stays read-only.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .errors import CairnError

# This module sits in cairn_lib -> bin -> the repository root.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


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
