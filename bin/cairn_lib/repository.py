"""What the worked repository holds, asked of git.

Where that repository *is* is ``configuration.py``'s question; this
module takes the answer as an argument and asks git the rest.

One question, and it is the same one for all three groups that ask it:
which files are in this working tree? Git already knows, and its answer
leaves out what is ignored — a slice registry checked against a build
directory would report findings nobody can fix. A file written this
session is in it, because a task that adds a trap, a ``binds`` entry or
a slice port is a task writing a record about code it has just created.

roady carries a module of this name too, and a much larger one: it moves
paths, reads branches and worktrees, stages and amends. None of that is
a question about a decision, a slice or a path, so none of it is here.
The two are not shared, because the tools ship separately and a shared
library is a third thing to version.

``_git_output`` fails when git fails. An exit code is never an answer
here.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .errors import CairnError


def present_files(root: Path) -> tuple[Path, ...]:
    """Every file the working tree holds under ``root``, relative to it.

    Tracked or not, as long as git does not ignore it. A path the index
    still holds but the tree has lost is not one of them, which is why
    the deleted list is subtracted rather than trusted away.

    Args:
        root: a git working tree; the repository being worked on.

    Returns:
        The present paths, sorted, relative to ``root``.

    Raises:
        CairnError: git is not installed, or ``root`` is not a working
            tree.
    """
    listing = _git_output(root, "ls-files", "-z", "--cached", "--others",
                          "--exclude-standard")
    gone = frozenset(_names(_git_output(root, "ls-files", "-z",
                                        "--deleted")))
    # Sorted and de-duplicated because git answers neither: the union
    # comes back others-then-cached rather than in one order, and
    # ``--cached`` prints a line per stage while a merge is conflicted.
    # ``load_traps`` promises traps in file order, and a findings list
    # that reshuffles with the index is one nobody can diff.
    return tuple(Path(name) for name in
                 sorted(set(_names(listing)) - gone))


def _names(listing: str) -> tuple[str, ...]:
    """The paths in one NUL-separated ``ls-files`` answer."""
    return tuple(name for name in listing.split("\0") if name)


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
