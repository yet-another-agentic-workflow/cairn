"""Which repository roady is working on, and where its store is.

The same shape as cairn's answer to the same question, and deliberately
not the same code: the two tools ship separately, and a project may
adopt either one alone. Sharing a module here would give both a
dependency neither of them wanted.

One filename, two shapes. ``.cairn/roady.yml`` declaring a ``store``
marks a **repository** and says nothing else; the same filename
declaring no ``store`` **is** a store's own configuration, and carries
what is about the board — who commits to it, where its overview lands.
Nothing is declared twice, so nothing can drift, and a file mixing the
two is refused by the ordinary unknown-key rule.

``discover`` answers **what the working directory is in**, walking up
the way git finds ``.git``. Two things stop it, and it prefers the
first:

```text
a repository   roady.yml declaring a store    everything works
a store        roady.yml declaring none       the board's own questions
```

The walk remembers the first store it passes and keeps going, so a store
nested inside its own checkout resolves to the checkout. Only a walk that
reaches the top without a repository falls back to the store it saw.

**The working directory is the only thing that says which repository.**
Never a stored path, a flag's default or an inferred sibling: a project
is worked by several worktrees at once, and a command that resolved to
any tree but the one it was run in would answer for somebody else's
branch without an error to notice. That is why a store answers only what
needs no working tree, rather than naming a checkout to borrow one from
— and why a directory is a store because it says so, not because of the
files it happens to hold.

``load`` reads both files into one frozen :class:`Configuration` of
absolute paths, which is what every command is handed.

``identity`` is who roady commits as. It is read and checked here and
applied by no command yet: the store still shares a repository with the
product, and a commit under roady's name would be a commit the
maintainer did not make. T024 separates them, and that is where the
identity starts being used.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .documents import MalformedDocument, parse
from .errors import RoadyError

# What marks a repository roady can work on, and what the file is
# called inside it. The directory is shared with cairn, one file per
# tool: a project that has both keeps two files, one that has either
# keeps one.
CONFIGURATION_DIRECTORY = ".cairn"
CONFIGURATION_FILE = "roady.yml"

# What a repository's marker file may declare, and what it means when
# it leaves it out. One key, because everything else a board needs is
# about the board rather than about the repository.
REPOSITORY_DEFAULTS = {
    "store": "doc/roadmap",
}

# What a store's own configuration may declare. ``overview`` has no
# entry because its default is derived from the store rather than
# fixed, and the store is the file's own directory.
STORE_DEFAULTS = {
    "identity": {"name": "roady", "email": "roady@localhost"},
    "overview": None,
}

# Where the overview lands when the file does not say: beside the store
# it describes, which is where it has always been written.
OVERVIEW_UNDER_STORE = Path("gen") / "tasks.csv"


class ConfigurationError(RoadyError):
    """The configuration could not be read. The message is for the user."""


class NoConfiguration(ConfigurationError):
    """The walk found no repository anywhere above the start.

    Its own type because it is the one configuration failure that has a
    fallback: cairn names a store on the command line in a repository
    that has no ``roady.yml``. A file that is there and will not be
    read is not this, and must not be stood in for by a flag.
    """


@dataclass(frozen=True)
class Identity:
    """Who roady commits as when it writes to a store of its own."""

    name: str
    email: str


@dataclass(frozen=True)
class Origin:
    """What the working directory turned out to be in.

    Exactly one field is set. ``repository`` is a checkout, and every
    command works there. ``store`` is a board with no checkout above
    it: the two commands that read a working tree refuse, and the rest
    answer, because a board's questions were never about a checkout.
    """

    repository: Path | None
    store: Path | None


@dataclass(frozen=True)
class Configuration:
    """Absolute paths to everything one command might read or write.

    Built once per process and handed to the command as an argument,
    never read from a module-level variable: a temporary directory has
    to be a valid answer to "which repository", which is what the test
    suite is built on.
    """

    root: Path | None
    store: Path
    overview: Path
    identity: Identity

    def relative(self, path: Path) -> str:
        """``path`` as this repository names it: POSIX, without a root.

        A path outside the repository keeps its absolute form, because
        a shortened one would resolve somewhere else. That is also what
        makes every command that prints a task path print the same
        string from every worktree of one project: a store is outside
        all of them, and so is everything when there is no root.
        """
        if self.root is None:
            return path.as_posix()
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    @classmethod
    def defaults(cls, root: Path) -> "Configuration":
        """The layout a repository gets when it declares nothing."""
        return cls.of(root, {})

    @classmethod
    def of(cls, root: Path | None, repository: dict,
           store_document: dict | None = None) -> "Configuration":
        """Both parsed documents, resolved against what each is about.

        Args:
            root: the repository the store hangs off, or None when the
                working directory is the store itself. None is not a
                missing value waiting for a default — it is the answer
                "there is no working tree here", and it is what ``task
                check`` and ``task accept`` refuse on.
            repository: what the marker file held, already checked for
                keys the schema does not declare.
            store_document: what the store's own file held, or None
                when it has none. Its paths hang off the store.

        Raises:
            ConfigurationError: a value is not the kind of thing the
                key is declared to hold.
        """
        root = None if root is None else root.resolve()
        store = store_of(root, repository)
        declared = _value(store_document or {}, STORE_DEFAULTS,
                          "overview")
        overview = (store / OVERVIEW_UNDER_STORE if declared is None
                    else _resolve(store, declared, "overview"))
        return cls(root=root, store=store, overview=overview,
                   identity=_identity(store_document or {}))


def configuration_file(directory: Path) -> Path:
    """Where ``directory`` keeps a roady file, if it keeps one."""
    return directory / CONFIGURATION_DIRECTORY / CONFIGURATION_FILE


def store_of(root: Path | None, repository: dict) -> Path:
    """Where a repository's marker file says its store is.

    Args:
        root: the repository root, already resolved, or None. With no
            root the declared value has to be absolute, which is what
            :func:`for_store` passes.
        repository: its parsed marker document.
    """
    return _resolve(root, _value(repository, REPOSITORY_DEFAULTS,
                                 "store"), "store")


def discover(start: Path) -> Origin:
    """What ``start`` sits in: a repository, or a store.

    Args:
        start: where to look first; a directory, or a file in one.

    Returns:
        An :class:`Origin` naming one of the two. A repository anywhere
        above wins over a store below it.

    Raises:
        NoConfiguration: neither, naming what was looked for and where
            the search began.
        ConfigurationError: a file was found and could not be read.
    """
    here = start.resolve()
    if here.is_file():
        here = here.parent
    standing_in = None
    for directory in (here, *here.parents):
        document = read_document(configuration_file(directory))
        if document is None:
            continue
        if "store" in document:
            return Origin(repository=directory, store=None)
        if standing_in is None:
            standing_in = directory
    if standing_in is not None:
        return Origin(repository=None, store=standing_in)
    raise NoConfiguration(
        f"no {CONFIGURATION_DIRECTORY}/{CONFIGURATION_FILE} in {here} "
        f"or any directory above it; roady reads the work records of "
        f"the repository it is run in, or the store it is run in"
    )


def load(root: Path) -> Configuration:
    """Read a repository's configuration, and its store's.

    Args:
        root: a repository root, as :func:`discover_root` returns one.

    Raises:
        ConfigurationError: either file is missing where one is
            required, will not parse, holds something other than a
            mapping, or declares a key its shape does not have.
    """
    path = configuration_file(root)
    repository = read_document(path)
    if repository is None:
        raise ConfigurationError(f"Cannot read {path}: no such file")
    _refuse_unknown(repository, path, REPOSITORY_DEFAULTS)
    store = store_of(root.resolve(), repository)
    return Configuration.of(root, repository,
                            store_configuration(store))


def store_configuration(store: Path) -> dict:
    """What a store declares about itself, or ``{}`` when it declares
    nothing.

    The file is optional: a store that has never been configured takes
    the defaults, which is what keeps ``--roadmap <store>`` working
    against one that carries no ``.cairn/`` at all.

    Raises:
        ConfigurationError: the file is there and will not parse, or
            declares a key a store's shape does not have.
    """
    path = configuration_file(store)
    document = read_document(path)
    if document is None:
        return {}
    _refuse_unknown(document, path, STORE_DEFAULTS)
    return document


def read_document(path: Path) -> dict | None:
    """One YAML mapping, or ``None`` when the file is not there.

    An empty file is ``{}``: it declares nothing, which is a shape
    rather than an absence.
    """
    if not path.is_file():
        return None
    try:
        content = parse(path.read_text(encoding="utf-8"))
    except (OSError, MalformedDocument) as error:
        raise ConfigurationError(
            f"Cannot read {path}: {error}"
        ) from error
    if content is None:
        return {}
    if not isinstance(content, dict):
        raise ConfigurationError(
            f"{path} does not contain a YAML mapping"
        )
    return content


def for_store(store: Path) -> Configuration:
    """What a store says about itself, with no repository behind it.

    The commands that write a working tree read ``root`` being None as
    their refusal; every other command reads the store, which is right
    here.

    Args:
        store: a directory whose ``roady.yml`` declares no store, as
            :func:`discover` returns one.
    """
    return Configuration.of(None, {"store": str(store)},
                            store_configuration(store))


def for_directory(start: Path) -> Configuration:
    """Discover what ``start`` is in, and read it."""
    found = discover(start)
    if found.repository is not None:
        return load(found.repository)
    return for_store(found.store)


def _refuse_unknown(document: dict, path: Path, schema: dict) -> None:
    """Name the first key this file's shape does not declare, and stop.

    The two shapes share a filename, so a key from the other one is the
    likely mistake and the message has to be readable as "that belongs
    in the other file".
    """
    for key, value in document.items():
        if key not in schema:
            raise ConfigurationError(
                f"{path}: unknown key '{key}'; this file reads "
                f"{', '.join(sorted(schema))}"
            )
        if key != "identity" or value is None:
            continue
        if not isinstance(value, dict):
            raise ConfigurationError(f"{path}: 'identity' is not a mapping")
        for field in value:
            if field not in STORE_DEFAULTS["identity"]:
                raise ConfigurationError(
                    f"{path}: unknown key 'identity.{field}'; this "
                    f"roady reads "
                    f"{', '.join(sorted(STORE_DEFAULTS['identity']))}"
                )


def _value(document: dict, schema: dict, key: str):
    """What the document says, or what the schema says instead."""
    value = document.get(key)
    return schema[key] if value is None else value


def _identity(document: dict) -> Identity:
    """Who roady commits as, key by key."""
    declared = document.get("identity") or {}
    return Identity(
        name=_text(declared.get("name")
                   or STORE_DEFAULTS["identity"]["name"],
                   "identity.name"),
        email=_text(declared.get("email")
                    or STORE_DEFAULTS["identity"]["email"],
                    "identity.email"),
    )


def _text(value, name: str) -> str:
    """One declared string, refused by name when it is not one."""
    if not isinstance(value, str):
        raise ConfigurationError(
            f"{name} is {value!r}; a name was expected"
        )
    return value


def _resolve(root: Path | None, value, name: str) -> Path:
    """One declared path, absolute and expanded."""
    if not isinstance(value, str):
        raise ConfigurationError(
            f"{name} is {value!r}; a path was expected"
        )
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    if root is None:
        raise ConfigurationError(
            f"{name} is '{value}'; with no repository to resolve it "
            f"against, an absolute path was expected"
        )
    return root / path
