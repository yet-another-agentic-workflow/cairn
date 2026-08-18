"""Which repository roady is working on, and where its store is.

The same shape as cairn's answer to the same question, and deliberately
not the same code: the two tools ship separately, and a project may
adopt either one alone. Sharing a module here would give both a
dependency neither of them wanted.

``discover_root`` finds the repository the way git finds ``.git`` — by
walking up from the working directory for ``.cairn/roady.yml``. ``load``
reads that file into one frozen :class:`Configuration` of absolute
paths, which is what every command is handed.

``identity`` is who roady commits as. It is read and checked here and
applied by no command yet: the store still shares a repository with the
product, and a commit under roady's name would be a commit the
maintainer did not make. T024 separates them, and that is where the
identity starts being used.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

try:
    import yaml
except ImportError as error:  # pragma: no cover - environment problem
    raise SystemExit(
        "PyYAML is required. Install it with:\n"
        "  pip install pyyaml        (or: apt install python3-yaml)"
    ) from error

from .errors import RoadyError

# What marks a repository roady can work on, and what the file is called
# inside it. The directory is shared with cairn, one file per tool: a
# project that has both keeps two files, one that has either keeps one.
CONFIGURATION_DIRECTORY = ".cairn"
CONFIGURATION_FILE = "roady.yml"

# Every key, and what it means when the file leaves it out. A path is
# relative to the repository root unless it is absolute, and ``~``
# expands. ``overview`` has no entry because its default is derived from
# the store rather than fixed.
DEFAULTS = {
    "store": "doc/roadmap",
    "identity": {"name": "roady", "email": "roady@localhost"},
    "overview": None,
}

# Where the overview lands when the file does not say: beside the store
# it describes, which is where it has always been written.
OVERVIEW_UNDER_STORE = Path("gen") / "tasks.csv"


class ConfigurationError(RoadyError):
    """The configuration could not be read. The message is for the user."""


@dataclass(frozen=True)
class Identity:
    """Who roady commits as when it writes to a store of its own."""

    name: str
    email: str


@dataclass(frozen=True)
class Configuration:
    """Absolute paths to everything one command might read or write.

    Built once per process and handed to the command as an argument,
    never read from a module-level variable: a temporary directory has
    to be a valid answer to "which repository", which is what the test
    suite is built on.
    """

    root: Path
    store: Path
    overview: Path
    identity: Identity

    def relative(self, path: Path) -> str:
        """``path`` as this repository names it: POSIX, without a root.

        A path outside the repository keeps its absolute form, because
        a shortened one would resolve somewhere else.
        """
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    @classmethod
    def defaults(cls, root: Path) -> "Configuration":
        """The layout a repository gets when it declares nothing."""
        return cls.of(root, {})

    @classmethod
    def of(cls, root: Path, document: dict) -> "Configuration":
        """One parsed configuration document, resolved against ``root``.

        Args:
            root: the repository the paths hang off.
            document: what the file held, already checked for keys the
                schema does not declare.

        Raises:
            ConfigurationError: a value is not the kind of thing the
                key is declared to hold.
        """
        root = root.resolve()
        store = _resolve(root, _value(document, "store"), "store")
        declared = _value(document, "overview")
        overview = (store / OVERVIEW_UNDER_STORE if declared is None
                    else _resolve(root, declared, "overview"))
        return cls(root=root, store=store, overview=overview,
                   identity=_identity(document))


def discover_root(start: Path) -> Path:
    """The repository ``start`` sits in, found by walking up.

    Args:
        start: where to look first; a directory, or a file in one.

    Returns:
        The first directory at or above ``start`` holding
        ``.cairn/roady.yml``.

    Raises:
        ConfigurationError: no such directory, naming what was looked
            for and where the search began.
    """
    here = start.resolve()
    if here.is_file():
        here = here.parent
    for directory in (here, *here.parents):
        if (directory / CONFIGURATION_DIRECTORY /
                CONFIGURATION_FILE).is_file():
            return directory
    raise ConfigurationError(
        f"no {CONFIGURATION_DIRECTORY}/{CONFIGURATION_FILE} in "
        f"{here} or any directory above it; roady reads the work "
        f"records of the repository it is run in"
    )


def load(root: Path) -> Configuration:
    """Read ``root``'s configuration file into a :class:`Configuration`.

    Args:
        root: a repository root, as :func:`discover_root` returns one.

    Raises:
        ConfigurationError: the file is missing, will not parse, holds
            something other than a mapping, or declares a key this
            version does not know.
    """
    path = root / CONFIGURATION_DIRECTORY / CONFIGURATION_FILE
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ConfigurationError(f"Cannot read {path}: {error}") from error
    if content is None:
        content = {}
    if not isinstance(content, dict):
        raise ConfigurationError(f"{path} does not contain a YAML mapping")
    _refuse_unknown(content, path)
    return Configuration.of(root, content)


def for_directory(start: Path) -> Configuration:
    """Discover the repository around ``start`` and read it."""
    return load(discover_root(start))


def _refuse_unknown(document: dict, path: Path) -> None:
    """Name the first key the schema does not declare, and stop."""
    for key, value in document.items():
        if key not in DEFAULTS:
            raise ConfigurationError(
                f"{path}: unknown key '{key}'; this roady reads "
                f"{', '.join(sorted(DEFAULTS))}"
            )
        if key != "identity" or value is None:
            continue
        if not isinstance(value, dict):
            raise ConfigurationError(f"{path}: 'identity' is not a mapping")
        for field in value:
            if field not in DEFAULTS["identity"]:
                raise ConfigurationError(
                    f"{path}: unknown key 'identity.{field}'; this "
                    f"roady reads "
                    f"{', '.join(sorted(DEFAULTS['identity']))}"
                )


def _value(document: dict, key: str):
    """What the document says, or what the default says instead."""
    value = document.get(key)
    return DEFAULTS[key] if value is None else value


def _identity(document: dict) -> Identity:
    """Who roady commits as, key by key."""
    declared = document.get("identity") or {}
    return Identity(
        name=_text(declared.get("name")
                   or DEFAULTS["identity"]["name"], "identity.name"),
        email=_text(declared.get("email")
                    or DEFAULTS["identity"]["email"], "identity.email"),
    )


def _text(value, name: str) -> str:
    """One declared string, refused by name when it is not one."""
    if not isinstance(value, str):
        raise ConfigurationError(
            f"{name} is {value!r}; a name was expected"
        )
    return value


def _resolve(root: Path, value, name: str) -> Path:
    """One declared path, absolute and expanded."""
    if not isinstance(value, str):
        raise ConfigurationError(
            f"{name} is {value!r}; a path was expected"
        )
    path = Path(value).expanduser()
    return path if path.is_absolute() else root / path
