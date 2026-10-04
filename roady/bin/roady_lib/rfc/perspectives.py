"""Where a project keeps its perspectives, and which file is one's.

A perspective is a short file saying what one point of view cares
about and the questions a review must answer for it. It belongs to the
product, not to the board, so it lives in the project's repository —
``doc/perspectives/<name>.md`` from the root — and is versioned with
the code it judges. The place is fixed rather than configured: a
repository's ``roady.yml`` declares the store and nothing else.

``rfc perspective`` is the one reader, so the review skill names a
command rather than a path, and the place can move without editing it.

It reads the directory and nothing else; it refuses rather than guess:
a name with no file, and a working directory in no repository, where
there is no product to read a perspective from.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from ..task.ids import is_slug
from .errors import RfcError

# From the repository's root.
DIRECTORY = PurePosixPath("doc", "perspectives")
SUFFIX = ".md"


def perspective_file(root: Path | None, name: str) -> Path:
    """The absolute path of one perspective's file.

    Args:
        root: the working directory's repository, or None in a store.
        name: the perspective, as a reviewer row spells it.

    Raises:
        RfcError: there is no repository, the name is not a word, or
            no file has that name; the message names the files there
            are.
    """
    if root is None:
        raise RfcError(
            "perspectives are files in a project's repository, and the "
            "working directory is in none; run this from the project's "
            "checkout")
    if not is_slug(name):
        raise RfcError(f"'{name}' is not a perspective name; lower case "
                       f"words joined by hyphens, as engineering")
    directory = root / DIRECTORY
    path = directory / f"{name}{SUFFIX}"
    if not path.is_file():
        raise RfcError(f"no perspective '{name}': {DIRECTORY}/{name}"
                       f"{SUFFIX} is not there; {_present(directory)}")
    return path


def present(directory: Path) -> tuple[str, ...]:
    """The perspective names that have a file, in name order."""
    if not directory.is_dir():
        return ()
    return tuple(sorted(path.stem for path in directory.iterdir()
                        if path.is_file() and path.suffix == SUFFIX))


def _present(directory: Path) -> str:
    names = present(directory)
    if not names:
        return f"{DIRECTORY} holds no perspective"
    return f"{DIRECTORY} holds {', '.join(names)}"
