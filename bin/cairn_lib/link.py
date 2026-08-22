"""The file that says which repository a roadmap store belongs to.

A store is a directory of work records with no repository inside it, so
a command run there cannot walk up to a checkout the way it can from
one. The pointer is what answers that: one key, one absolute path, in
the store's own ``.cairn/``.

**cairn never writes one.** The file is roady's to maintain — ``roady
roadmap store --link`` writes it, once per clone, and makes sure the
store ignores it — because it is about the store, and the store is
roady's. cairn reads it so that a command run from inside the board
answers the way it answers from the checkout, which is the whole of
what this module is for. No import crosses between the two tools: this
is a deliberate copy of the reading half, as :mod:`documents` is a
deliberate copy of the parser.

cairn's own configuration does not move into the store, either. Its
records — the decisions, the principles, the slice registries — are the
project's rather than the board's, so ``cairn.yml`` stays in the
repository and this file only ever says where that repository is.

``CONFIGURATION_DIRECTORY`` is declared here rather than in
:mod:`configuration`, which is the module one would look in first: that
module is built on this one, and the directory is the ground both files
stand in.
"""

from __future__ import annotations

from pathlib import Path

from .documents import MalformedDocument, parse
from .errors import ConfigurationError

# Where a project keeps its tool files: one directory, one file per
# tool, plus this pointer, which belongs to no tool.
CONFIGURATION_DIRECTORY = ".cairn"

# What the pointer is called, and the one key it holds. The names are
# roady's format, read here rather than agreed by an import.
POINTER_FILE = "repository.local.yml"
POINTER_KEY = "repository"

# The command that writes and repairs it, named in every message about
# a pointer that no longer resolves. It is roady's, because the file is.
REPAIR_COMMAND = "roady roadmap store --link"


def pointer(store: Path) -> Path:
    """Where ``store`` keeps the pointer, whether or not it is there."""
    return store / CONFIGURATION_DIRECTORY / POINTER_FILE


def read(store: Path) -> Path | None:
    """The repository ``store`` names, or ``None`` when it names none.

    Args:
        store: a directory that may be a store.

    Returns:
        The absolute path the pointer holds. ``None`` when there is no
        pointer file, which is the ordinary case for every directory a
        walk passes through.

    Raises:
        ConfigurationError: the file is there and will not parse, is
            not a mapping, declares a key this version does not know,
            or holds something other than an absolute path.
    """
    path = pointer(store)
    if not path.is_file():
        return None
    try:
        content = parse(path.read_text(encoding="utf-8"))
    except (OSError, MalformedDocument) as error:
        raise ConfigurationError(
            f"Cannot read {path}: {error}"
        ) from error
    return _repository(content if content is not None else {}, path)


def _repository(document, path: Path) -> Path:
    """The one path a parsed pointer holds, refused by name otherwise."""
    if not isinstance(document, dict):
        raise ConfigurationError(
            f"{path} does not contain a YAML mapping"
        )
    for key in document:
        if key != POINTER_KEY:
            raise ConfigurationError(
                f"{path}: unknown key '{key}'; this file holds "
                f"'{POINTER_KEY}' and nothing else"
            )
    declared = document.get(POINTER_KEY)
    if not isinstance(declared, str):
        raise ConfigurationError(
            f"{path}: '{POINTER_KEY}' is {declared!r}; a path was "
            f"expected"
        )
    repository = Path(declared).expanduser()
    if not repository.is_absolute():
        raise ConfigurationError(
            f"{path}: '{POINTER_KEY}' is '{declared}'; an absolute "
            f"path was expected, because this file is read from "
            f"whatever directory a command was run in"
        )
    return repository
