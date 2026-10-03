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

**The store is not a repository, and every worktree names the same
one.** A relative ``store`` that stays inside the checkout — measured
against the top of the worktree holding the file — is that worktree's
own copy, on that worktree's branch. One that leaves it is resolved
from the same place in the **main** worktree instead, which git lists
first from every worktree of one repository: a worktree a harness puts
inside the checkout reads ``../roadmap`` from where the main checkout
does, rather than finding a directory beside itself that is not there.
Only the store is anchored there; ``root`` stays the working
directory's. Where git cannot say — no git, no repository, a bare one
— the checkout is its own anchor, as before.

``load`` reads both files into one frozen :class:`Configuration` of
absolute paths, which is what every command is handed.

``identity`` is who roady commits as. It is read and checked here and
applied by no command yet: the store still shares a repository with the
product, and a commit under roady's name would be a commit the
maintainer did not make. T024 separates them, and that is where the
identity starts being used.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .documents import MalformedDocument, parse
from .errors import RoadyError
from .repository import main_worktree, repository_root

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
    it: the two commands that need a working tree refuse, and the rest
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

    ``anchor`` is where a relative ``store`` was read from — the root,
    or its place in the main worktree — and None when the store was
    named by an absolute path or there is no root to read one from.
    """

    root: Path | None
    store: Path
    overview: Path
    identity: Identity
    anchor: Path | None = None

    def relative(self, path: Path) -> str:
        """``path`` as this repository names it: POSIX, without a root.

        A path outside the repository keeps its absolute form, because
        a shortened one would resolve somewhere else. That is also what
        makes every command that prints a task path print the same
        string from every worktree of one project: a store is outside
        all of them, and so is everything when there is no root. That
        form is normalised, so a store anchored at the main worktree
        prints without the ``..`` it was declared with.
        """
        if self.root is None:
            return path.as_posix()
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return Path(os.path.normpath(path)).as_posix()

    def spelled(self, path: Path) -> str:
        """``path`` as a file in this repository would write it.

        Relative to ``anchor``, where the store was declared from: the
        root, or for a store anchored at the main worktree the same
        place in it. The files are the same in every worktree, so the
        spelling a scan looks for has to be too — a nested worktree
        scanning for an absolute path would pass what the main checkout
        catches. With no anchor the store was named outright, and a
        file names it the same way: absolute.

        ``relpath`` rather than ``relative_to``, which refuses a path
        outside the anchor — and a store named by ``--roadmap`` arrives
        absolute, outside every checkout, however the repository
        declares it.
        """
        if self.anchor is None:
            return path.as_posix()
        return Path(os.path.relpath(os.path.normpath(path),
                                    self.anchor)).as_posix()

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
                accept`` and ``task check --install-hook`` refuse on.
            repository: what the marker file held, already checked for
                keys the schema does not declare.
            store_document: what the store's own file held, or None
                when it has none. Its paths hang off the store.

        Raises:
            ConfigurationError: a value is not the kind of thing the
                key is declared to hold.
        """
        root = None if root is None else root.resolve()
        store, anchor = _located(root, repository)
        return cls.of_store(root, store, store_document, anchor)

    @classmethod
    def of_store(cls, root: Path | None, store: Path,
                 store_document: dict | None = None,
                 anchor: Path | None = None) -> "Configuration":
        """A repository's root and a store already resolved.

        What ``--roadmap`` builds: the store it names, read with its own
        file, and the root and anchor the working directory's
        configuration has — the flag replaces the store and nothing
        else, so a file names it the way the repository declares it.

        Args:
            root: resolved, or None when the working directory is a
                store.
            store: absolute.
            store_document: what the store's own file held, or None.
            anchor: where a relative store was resolved from, or None
                when it was declared absolute; see the class.
        """
        declared = _value(store_document or {}, STORE_DEFAULTS,
                          "overview")
        overview = (store / OVERVIEW_UNDER_STORE if declared is None
                    else _resolve(store, declared, "overview"))
        return cls(root=root, store=store, overview=overview,
                   identity=_identity(store_document or {}),
                   anchor=anchor)


def configuration_file(directory: Path) -> Path:
    """Where ``directory`` keeps a roady file, if it keeps one."""
    return directory / CONFIGURATION_DIRECTORY / CONFIGURATION_FILE


def store_of(root: Path | None, repository: dict) -> Path:
    """Where a repository's marker file says its store is.

    A relative value leaving the checkout is anchored at the main
    worktree; see the module docstring. git is asked only then, so a
    store inside the checkout or an absolute one needs no git at all.

    Args:
        root: the repository root, already resolved, or None. With no
            root the declared value has to be absolute, which is what
            :func:`for_store` passes.
        repository: its parsed marker document.
    """
    store, _ = _located(root, repository)
    return store


def _located(root: Path | None,
             repository: dict) -> tuple[Path, Path | None]:
    """The store, and the directory its relative value was read from —
    None when the value was not relative."""
    value = _value(repository, REPOSITORY_DEFAULTS, "store")
    store = _resolve(root, value, "store")
    if root is None or _declared_absolute(value):
        return store, None
    if _inside(store, root):
        return store, root
    anchor = _anchor(root, store)
    return anchor / store.relative_to(root), anchor


def _declared_absolute(value: str) -> bool:
    """Whether the file named the store outright, ``~`` included."""
    return Path(value).expanduser().is_absolute()


def _anchor(root: Path, store: Path) -> Path:
    """Where a store leaving ``root`` is read from: ``root``'s place in
    the main worktree, or ``root`` itself when it stays in the checkout.

    Measured against the top of the worktree rather than against
    ``root``: a ``.cairn/`` below the top may name a store elsewhere in
    its own checkout, and that is still the worktree's own copy.
    """
    try:
        top = repository_root(root)
        main = main_worktree(root)
    except RoadyError:
        return root
    if main is None or _inside(store, top) or not _inside(root, top):
        return root
    return main / root.relative_to(top)


def _inside(path: Path, directory: Path) -> bool:
    """Whether ``path``, its ``..`` collapsed, is ``directory`` or in it.

    Lexical, because a store that has not been created yet still has
    an answer, and resolving a symlink would ask the disk.
    """
    return Path(os.path.normpath(path)).is_relative_to(directory)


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
    root = root.resolve()
    store, anchor = _located(root, repository)
    return Configuration.of_store(root, store, store_configuration(store),
                                  anchor)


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
