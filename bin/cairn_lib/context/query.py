"""A queried path, as the repository names it.

Every glob ``context`` asks — a slice's ``owns``, a record's ``binds``, a
trap's, the tokens roady matches a task by — is written relative to the
repository root. A caller has a path in whatever form is at hand: an
absolute one, one relative to the directory it is standing in, or the
root-relative form every record uses, typed from a subdirectory. Asked
as typed, the first two match nothing and the answer is a confident
"outside every registry". This module turns each into the root-relative
form, so that every spelling of one file is one question.

**A relative path means "from here"**, as in every other tool, and the
root is the fallback: an agent standing in ``frontend/`` also types
``frontend/lib/x.dart``, the form every record uses. The working
directory's reading is taken when it exists; otherwise the root's, when
that exists; otherwise the working directory's again — the file about
to be written, placed where a shell would place it. When both exist and
are different files, the working directory's is answered and the other
is kept, so the answer can say which file it did not answer about.

It refuses nothing itself: it says what each query is, and the caller
refuses.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

__all__ = ["Placed", "place"]


@dataclass(frozen=True)
class Placed:
    """One query, as typed and as the repository names it.

    Args:
        typed: the path as the caller gave it.
        form: the path relative to the root, POSIX, ``.`` for the root
            itself; None when it lies outside the root.
        passed_over: the root's reading, absolute, when it exists too
            and is a different file from the one answered; otherwise
            None.
    """

    typed: str
    form: str | None
    passed_over: Path | None = None


def place(query: str, working_directory: Path, root: Path) -> Placed:
    """Which file ``query`` names: from here first, then from the root.

    Args:
        query: the path as the caller gave it.
        working_directory: what a relative ``query`` is relative to
            first.
        root: the repository the answer is about; physical, as
            :class:`~cairn_lib.configuration.Configuration` holds it.
    """
    readings = _readings(query, working_directory, root)
    present = [reading for reading in readings if reading.exists()]
    chosen = present[0] if present else readings[0]
    passed_over = None
    if len(present) == 2 and not os.path.samefile(*present):
        passed_over = present[1]
    return Placed(query, _below(chosen, root), passed_over)


def _readings(query: str, working_directory: Path,
              root: Path) -> tuple[Path, ...]:
    """Where ``query`` could be: from here, then from the root.

    The root's reading is one only for a relative path that stays inside
    the root, because that is what a root-relative spelling is; a path
    climbing out of it was written from where the caller stands.
    """
    from_here = _normal(working_directory / query)
    from_root = _normal(root / query)
    if from_root == from_here or _below(from_root, root) is None:
        return (from_here,)
    return (from_here, from_root)


def _below(path: Path, root: Path) -> str | None:
    """``path`` relative to ``root``, or None when it is outside.

    Lexical first: ``..`` and ``.`` are already folded without touching
    the disk, which is right for the file about to be written, and a
    symlink inside the checkout keeps the name it was asked by. Only
    when that lands outside is the path resolved, for a prefix spelled
    through a symlink: a shell's ``$PWD`` may be logical, and ``root``
    is physical — which is why ``root`` itself is never resolved here.
    """
    found = _relative(path, root)
    if found is None:
        found = _relative(path.resolve(), root)
    return found


def _relative(path: Path, root: Path) -> str | None:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return None


def _normal(path: Path) -> Path:
    """``path`` with its ``..`` and ``.`` folded, without the disk."""
    return Path(os.path.normpath(path))
