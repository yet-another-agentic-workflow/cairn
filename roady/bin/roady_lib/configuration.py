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

``discover`` finds the repository the way git finds ``.git``, by
walking up from the working directory, and it stops at whichever of two
markers it meets first: a ``roady.yml`` declaring a store, or the
pointer :mod:`link` describes. The second is what lets a command run
from inside the store, which is where every file the task skills write
actually lives. A store nested inside its own repository needs no
pointer at all: its configuration declares no store, so the walk passes
it and reaches the repository's marker above.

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

from . import link
from .documents import MalformedDocument, parse
from .errors import ConfigurationError

# Where a project keeps its tool files, and what roady's is called
# inside it. The directory is shared with cairn, one file per tool: a
# project that has both keeps two files, one that has either keeps one.
# The directory comes from :mod:`link`, which is the module below this
# one; it is re-exported here because this is where a reader looks.
CONFIGURATION_DIRECTORY = link.CONFIGURATION_DIRECTORY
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


class NoConfiguration(ConfigurationError):
    """The walk found no marker at all, anywhere above the start.

    Its own type because it is the one configuration failure that has a
    fallback: cairn names a store on the command line in a repository
    that has no ``roady.yml``. A pointer that will not resolve is not
    this — it is an answer that is wrong, and it has to reach the user.
    """


@dataclass(frozen=True)
class Identity:
    """Who roady commits as when it writes to a store of its own."""

    name: str
    email: str


@dataclass(frozen=True)
class Repository:
    """Which checkout a command is about, and how it was reached.

    ``linked`` is true when the walk arrived through a pointer rather
    than from the working directory — that is, when the command is
    being run from inside the store. The commands that write a working
    tree say so before they act, because the tree is then one the
    reader is not standing in.
    """

    root: Path
    linked: bool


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
    linked: bool = False

    def relative(self, path: Path) -> str:
        """``path`` as this repository names it: POSIX, without a root.

        A path outside the repository keeps its absolute form, because
        a shortened one would resolve somewhere else. That is also what
        makes every command that prints a task path print the same
        string whichever checkout ``root`` names: a store is outside
        all of them.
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
    def of(cls, root: Path, repository: dict,
           store_document: dict | None = None,
           linked: bool = False) -> "Configuration":
        """Both parsed documents, resolved against what each is about.

        Args:
            root: the repository the store hangs off.
            repository: what the marker file held, already checked for
                keys the schema does not declare.
            store_document: what the store's own file held, or None
                when it has none. Its paths hang off the store.
            linked: whether the repository was reached through a
                pointer.

        Raises:
            ConfigurationError: a value is not the kind of thing the
                key is declared to hold.
        """
        root = root.resolve()
        store = store_of(root, repository)
        declared = _value(store_document or {}, STORE_DEFAULTS,
                          "overview")
        overview = (store / OVERVIEW_UNDER_STORE if declared is None
                    else _resolve(store, declared, "overview"))
        return cls(root=root, store=store, overview=overview,
                   identity=_identity(store_document or {}),
                   linked=linked)


def configuration_file(directory: Path) -> Path:
    """Where ``directory`` keeps a roady file, if it keeps one."""
    return directory / CONFIGURATION_DIRECTORY / CONFIGURATION_FILE


def store_of(root: Path, repository: dict) -> Path:
    """Where a repository's marker file says its store is.

    Args:
        root: the repository root, already resolved.
        repository: its parsed marker document.
    """
    return _resolve(root, _value(repository, REPOSITORY_DEFAULTS,
                                 "store"), "store")


def discover(start: Path) -> Repository:
    """The repository ``start`` is about, found by walking up.

    Args:
        start: where to look first; a directory, or a file in one.

    Returns:
        The first repository reached: a directory whose ``roady.yml``
        declares a store, or the one a store's pointer names.

    Raises:
        NoConfiguration: no marker of either kind, naming what was
            looked for and where the search began.
        ConfigurationError: a marker was found and could not be read,
            or a pointer no longer resolves.
    """
    here = start.resolve()
    if here.is_file():
        here = here.parent
    for directory in (here, *here.parents):
        if _declares_store(directory):
            return Repository(root=directory, linked=False)
        pointed = link.read(directory)
        if pointed is not None:
            return Repository(root=_verified(directory, pointed),
                              linked=True)
    raise NoConfiguration(
        f"no {CONFIGURATION_DIRECTORY}/{CONFIGURATION_FILE} naming a "
        f"store, and no {CONFIGURATION_DIRECTORY}/"
        f"{link.POINTER_FILE}, in {here} or any directory above it; "
        f"roady reads the work records of the repository it is run in"
    )


def load(root: Path, linked: bool = False) -> Configuration:
    """Read a repository's configuration, and its store's.

    Args:
        root: a repository root, as :func:`discover` returns one.
        linked: whether it was reached through a pointer.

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
    return Configuration.of(root, repository,
                            store_configuration(store_of(root.resolve(),
                                                         repository)),
                            linked)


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


def for_directory(start: Path) -> Configuration:
    """Discover the repository around ``start`` and read it."""
    found = discover(start)
    return load(found.root, found.linked)


def _declares_store(directory: Path) -> bool:
    """Whether ``directory`` is a repository roady can work on.

    The key rather than its value: a marker file may leave ``store``
    empty and take the default, and a store's own configuration is the
    one that does not mention the key at all.
    """
    document = read_document(configuration_file(directory))
    return document is not None and "store" in document


def _verified(store: Path, repository: Path) -> Path:
    """``repository``, once it agrees that ``store`` is its store.

    A pointer is machine-local and nothing keeps it true: a checkout
    moves, is deleted, or is repointed at a different board. Every way
    that can go wrong ends here rather than in a command acting on the
    wrong tree, and the message names the file, what it holds, what was
    wrong with it, and the one command that repairs it.
    """
    path = link.pointer(store)
    repair = ("run 'roady roadmap store --link' from the checkout to "
              "repair it")
    document = read_document(configuration_file(repository))
    if document is None or "store" not in document:
        raise ConfigurationError(
            f"{path} names {repository} as this store's repository, "
            f"and there is no {CONFIGURATION_DIRECTORY}/"
            f"{CONFIGURATION_FILE} declaring a store there; {repair}"
        )
    _refuse_unknown(document, configuration_file(repository),
                    REPOSITORY_DEFAULTS)
    declared = store_of(repository.resolve(), document)
    if declared.resolve() != store.resolve():
        raise ConfigurationError(
            f"{path} names {repository} as this store's repository, "
            f"and that repository's store is {declared} rather than "
            f"{store}; {repair}"
        )
    return repository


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


def _resolve(root: Path, value, name: str) -> Path:
    """One declared path, absolute and expanded."""
    if not isinstance(value, str):
        raise ConfigurationError(
            f"{name} is {value!r}; a path was expected"
        )
    path = Path(value).expanduser()
    return path if path.is_absolute() else root / path
