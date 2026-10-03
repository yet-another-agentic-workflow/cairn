"""A queried path, as the repository names it.

Every glob ``context`` asks — a slice's ``owns``, a record's ``binds``, a
trap's, the tokens roady matches a task by — is written relative to the
repository root. A caller has a path in whatever form is at hand: an
absolute one, one relative to the directory it is standing in, or the
root-relative form every record uses, typed from a subdirectory. Asked
as typed, the first two match nothing and the answer is a confident
"outside every registry". This module turns each into the root-relative
form, so that every spelling of one file is one question.

**A relative path is read two ways**, from the working directory and
from the root, because an agent standing in ``frontend/`` types both
``lib/x.dart`` and ``frontend/lib/x.dart`` and means the same file.
Whichever reading exists on disk is the one meant. When both exist and
are different files nothing here can tell which was meant, and the
query says so rather than guess. When neither exists — the file about
to be written — the working directory's reading stands, as a shell
would read it.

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
        rivals: when the two readings of a relative path are different
            files that both exist, both of them, the working
            directory's first, each as the root names it; otherwise
            empty. A query with rivals has no answer.
    """

    typed: str
    form: str | None
    rivals: tuple[str, ...] = ()


def place(query: str, working_directory: Path, root: Path) -> Placed:
    """Which file ``query`` names, read from here and from the root.

    Args:
        query: the path as the caller gave it.
        working_directory: what a relative ``query`` is relative to
            first.
        root: the repository the answer is about; physical, as
            :class:`~cairn_lib.configuration.Configuration` holds it.
    """
    readings = _readings(query, working_directory, root)
    present = [reading for reading in readings if reading.exists()]
    if len(present) == 2 and not os.path.samefile(*present):
        return Placed(query, None, tuple(_spelled(reading, root)
                                         for reading in present))
    chosen = present[0] if len(present) == 1 else readings[0]
    return Placed(query, _below(chosen, root))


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


def _spelled(path: Path, root: Path) -> str:
    """A reading as the root names it, or whole when it is outside."""
    return _below(path, root) or str(path)


def _normal(path: Path) -> Path:
    """``path`` with its ``..`` and ``.`` folded, without the disk."""
    return Path(os.path.normpath(path))
