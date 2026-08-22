"""The file that says which repository a store belongs to.

A store is a directory of records with no repository inside it, so a
command run there cannot walk up to a checkout the way it can from one.
The pointer is what answers that: one key, one absolute path, in the
store's own ``.cairn/``.

It is machine-local and never tracked. A store has a remote and is
cloned beside a checkout whose location is that clone's own business, so
a tracked line naming one machine's checkout would be wrong on every
other. ``roady roadmap store --link`` writes it, once per clone, and
makes sure the store ignores it — the same shape as ``task check
--install-hook``, which is the other piece of per-clone plumbing a
command turns on rather than a person.

The pointer is neither tool's configuration: it states a fact about a
directory, and both tools read it. roady writes it; cairn keeps a module
of the same shape that only reads. No import crosses between them,
because the two ship separately.

``CONFIGURATION_DIRECTORY`` is declared here rather than in
:mod:`configuration`, which is the module one would look in first: that
module is built on this one, and the directory is the ground both files
stand in. Nothing here prints, and every path is an argument, so a test
can point the whole of it at a temporary directory.
"""

from __future__ import annotations

from pathlib import Path

from .documents import MalformedDocument, parse
from .errors import ConfigurationError

# Where a project keeps its tool files: one directory, one file per
# tool, plus this pointer, which belongs to no tool.
CONFIGURATION_DIRECTORY = ".cairn"

# What the pointer is called, and the one key it holds. The ``.local.``
# infix is what carries the ignore rule, so a second machine-local file
# would be covered by the line already there.
POINTER_FILE = "repository.local.yml"
POINTER_KEY = "repository"

# What the store's ignore file has to say for the pointer never to be
# committed, and where it says it.
IGNORE_FILE = ".gitignore"
IGNORE_LINE = "*.local.yml"

_TEMPLATE = """\
# Which repository this store belongs to, on this machine.
#
# Written by 'roady roadmap store --link' and never by hand, and never
# committed: the path is this clone's, not the project's.

{key}: {repository}
"""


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


def write(store: Path, repository: Path) -> Path:
    """Point ``store`` at ``repository``, replacing any earlier answer.

    Args:
        store: the store to write into. Its ``.cairn/`` is created when
            it is not there, because a store need not have one.
        repository: the checkout to name. Absolute, since the file is
            read from whatever directory a command was run in.

    Returns:
        The file written, for the caller to name.
    """
    path = pointer(store)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        _TEMPLATE.format(key=POINTER_KEY, repository=repository),
        encoding="utf-8",
    )
    return path


def ensure_ignored(store: Path) -> bool:
    """Make sure ``store`` never commits the pointer.

    The rule goes in the store's own ignore file rather than in the
    clone's ``.git/info/exclude``: the pointer is written once per
    clone, and a rule that had to be written once per clone as well is
    one that will be missing in the clone that matters.

    Args:
        store: the store whose ignore file to check, and extend.

    Returns:
        True when the line was added, False when it was already there.
    """
    path = store / IGNORE_FILE
    existing = (path.read_text(encoding="utf-8") if path.is_file()
                else "")
    if IGNORE_LINE in [line.strip() for line in existing.splitlines()]:
        return False
    separator = "" if existing == "" or existing.endswith("\n") else "\n"
    path.write_text(f"{existing}{separator}{IGNORE_LINE}\n",
                    encoding="utf-8")
    return True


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
