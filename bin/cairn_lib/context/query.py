"""A queried path, as the repository names it.

Every glob ``context`` asks — a slice's ``owns``, a record's ``binds``, a
trap's, the tokens roady matches a task by — is written relative to the
repository root. A caller has a path in whatever form is at hand: an
absolute one, or one relative to the directory it is standing in, which
in a project of several components is rarely the root. Asked as typed,
either matches nothing and the answer is a confident "outside every
registry". This module turns both into the root-relative form, so that
every spelling of one file is one question.

It decides nothing else and refuses nothing: a path outside the
checkout comes back as ``None``, and the caller says so.
"""

from __future__ import annotations

import os
from pathlib import Path

__all__ = ["repository_form"]


def repository_form(query: str, working_directory: Path,
                    root: Path) -> str | None:
    """``query`` relative to ``root``, POSIX, or None when outside it.

    Lexical first: ``..`` and ``.`` are folded without touching the
    disk, which is right for the file about to be written — the main
    case, and one that does not exist yet. Only when that lands outside
    is the path resolved, for a prefix spelled through a symlink: the
    working directory is the physical one, and a shell's ``$PWD`` may
    not be.

    Args:
        query: the path as the caller gave it.
        working_directory: what a relative ``query`` is relative to.
        root: the repository the answer is about.

    Returns:
        The path as every record names it — ``.`` for the root itself —
        or None when neither reading lies inside ``root``.
    """
    spelled = Path(os.path.normpath(working_directory / query))
    found = _below(spelled, root)
    if found is None:
        found = _below(spelled.resolve(), root.resolve())
    return found


def _below(path: Path, root: Path) -> str | None:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return None
