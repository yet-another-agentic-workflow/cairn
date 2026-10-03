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
``frontend/lib/x.dart``, the form every record uses. Which of the two
was meant is read off the disk: under each base, how many leading
components of the path exist — all of them when the file does. The
reading that gets further is the one meant, and a tie is from here.
That one count covers the file that exists and the file about to be
written alike: ``lib/new.dart`` typed in ``lib/`` is the root's, there
being no ``lib/lib/``, and so is ``lib/newdir/x.dart``.

When the two tie and got anywhere at all, both are plausible: the
working directory's is answered and the other is kept, so the answer
can say which one it did not answer about. Not when the root's holds
the working directory's: ``lib`` typed in ``lib/`` beside a
``lib/lib/`` is answered as that, and the root's ``lib`` already holds
it. And not when as far as both got is one place through a link —
``test/x.dart`` from ``lib/`` beside ``lib/test -> ../test`` — where
there is one file and the root's spelling is answered, being the one
every glob is written in. A tie at nothing — ``new.dart`` or ``.``
from ``lib/`` — is a new name or the directory itself, and is not
noted.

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
        passed_over: the root's reading, absolute, when it got as far
            as the one answered, and that is somewhere, another place
            than the one answered and not holding it; otherwise None.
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
    if len(readings) == 1:
        return Placed(query, _below(readings[0], root))
    here, from_root = readings
    parts = Path(os.path.normpath(query)).parts
    depth = _reach(working_directory, parts)
    root_depth = _reach(root, parts)
    tie = root_depth == depth >= 1
    if root_depth > depth or (
            tie and _one_place(working_directory, root, parts[:depth])):
        return Placed(query, _below(from_root, root))
    passed_over = from_root if tie and _apart(here, from_root) else None
    return Placed(query, _below(here, root), passed_over)


def _reach(base: Path, parts: tuple[str, ...]) -> int:
    """How many leading ``parts`` exist on disk under ``base``."""
    found = 0
    for part in parts:
        base = base / part
        if not base.exists():
            break
        found += 1
    return found


def _one_place(working_directory: Path, root: Path,
               reached: tuple[str, ...]) -> bool:
    """Whether as far as both readings got is one place through a link.

    Then the root's spelling is the one to answer: it is the name the
    records use, and a link's — ``lib/test/…`` through ``lib/test ->
    ../test`` — is a path no glob holds.
    """
    return os.path.samefile(working_directory.joinpath(*reached),
                            root.joinpath(*reached))


def _apart(here: Path, from_root: Path) -> bool:
    """Whether the root's reading is a place the answer did not cover.

    Not when the root's reading holds this one — ``lib`` from ``lib/``
    beside a ``lib/lib/`` is inside the root's ``lib``. The other way
    round cannot happen: both readings are folded, a path that climbs
    out of the root has no root's reading, and any other is deeper
    below the working directory than below the root.
    """
    return not here.is_relative_to(from_root)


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
