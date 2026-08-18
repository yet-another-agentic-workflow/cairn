"""What the worked repository holds, asked of git.

Where that repository *is* is ``configuration.py``'s question; this
module takes the answer as an argument and asks git the rest.

One question, and it is the same one for all three groups that ask it:
what does this repository track? Git already knows, and its answer
excludes what is generated — a slice registry checked against a build
directory would report findings nobody can fix.

roady carries a module of this name too, and a much larger one: it
moves tracked files, reads branches and worktrees, stages and amends.
None of that is a question about a decision, a slice or a path, so none
of it is here. The two are not shared, because the tools ship
separately and a shared library is a third thing to version.

``_git_output`` fails when git fails. An exit code is never an answer
here.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .errors import CairnError


def tracked_files(root: Path) -> tuple[Path, ...]:
    """Every file git tracks in ``root``, relative to it.

    Args:
        root: a git working tree; the repository being worked on.

    Returns:
        The tracked paths, in git's order, relative to ``root``.

    Raises:
        CairnError: git is not installed, or ``root`` is not a working
            tree.
    """
    listing = _git_output(root, "ls-files", "-z")
    return tuple(Path(name) for name in listing.split("\0") if name)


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
