"""Which repository cairn is working on, and where its records live.

The tool used to answer both questions from its own location on disk:
``parents[2]`` of a module file is *the repository this file is
installed in*. That is right for a tool that ships inside one
repository and wrong for one used on several, so both answers now come
from the worked repository itself.

``discover_root`` finds it the way git finds ``.git`` — by walking up
from the working directory for ``.cairn/cairn.yml``. Not a flag,
because a flag on every command is the thing a configuration file
exists to avoid; and not an environment variable, because that is
invisible state that differs between two terminals on one machine
while the filesystem answers "which checkout am I in" already.

One directory has no repository above it and is where a question is
often asked from: the roadmap store, which is a sibling of the checkout
rather than a folder in it. It carries a pointer at its repository —
:mod:`link`, roady's file to write and cairn's only to read — and the
walk takes that as a marker too, cross-checking it against
``roadmap.store`` so that a stale one fails rather than answering for
the wrong project.

``load`` reads that file into one frozen :class:`Configuration` of
absolute paths, which is what every loader is handed. An absent key
falls back to today's layout, so a nearly empty file works; an unknown
key is refused by name, because a silently ignored key makes a
misconfiguration look like a default.

The file says where a corpus *starts*, never what it contains. The
slice registries name their own directories inside the architecture
schema and the record file names are globs in ``adr/loading.py``;
neither becomes a key here.

``roadmap`` names the tool that holds the work records and the store to
ask it about. cairn does not read that store — it runs the provider,
passing the store — so the key is what makes a project's declaration
the one its questions are answered from.

``friction.store`` is the one path that points outside the repository
by design: several worktrees share one project's inbox, so a store
inside the tree would either silo per worktree or have to be tracked.
It has no default. A project that records no friction leaves it unset
and the friction commands say so, rather than inventing a directory
whose absence would look like an empty inbox.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import link
from .documents import MalformedDocument, parse
from .errors import ConfigurationError

# What marks a repository cairn can work on, and what the file is
# called inside it. The directory is its own marker: ``.cairn/`` is
# also where a second tool's configuration goes, and where the pointer
# :mod:`link` describes lives. The directory name comes from that
# module, which is the one below this; it is re-exported here because
# this is where a reader looks.
CONFIGURATION_DIRECTORY = link.CONFIGURATION_DIRECTORY
CONFIGURATION_FILE = "cairn.yml"

# The one roadmap tool this version knows. ``roadmap.provider`` is a
# named integration point rather than a dispatch table: there is one
# implementation, and a second one is what would say what an interface
# should look like.
ROADY = "roady"

# Every key, and what it means when the file leaves it out. A path is
# relative to the repository root unless it is absolute, and ``~``
# expands.
DEFAULTS = {
    "records": {
        "adr": "doc/adr",
        "areas": "doc/areas.yml",
        "principles": "doc/principles",
    },
    "architecture": {
        "slices": "doc/architecture/slices/schema.yml",
        "traps": "doc/architecture/traps/schema.yml",
    },
    "roadmap": {
        "provider": ROADY,
        "store": "doc/roadmap",
    },
    "friction": {
        "store": None,
    },
}

# The schema of the corpus, read from the corpus directory. Not a key
# of its own: one directory is what a project points at, and the file
# it holds is the format's business.
ADR_SCHEMA_FILE = "schema.yml"
ADR_AUDIT_LEDGER_FILE = "audit-ledger.yml"


@dataclass(frozen=True)
class Configuration:
    """Absolute paths to everything one command might read or write.

    Built once per process and handed to the loaders, never read from
    a module-level variable: a temporary directory has to be a valid
    answer to "which repository", which is what the test suites are
    built on.
    """

    root: Path
    adr: Path
    areas: Path
    principles: Path
    slices: Path
    traps: Path
    roadmap_provider: str
    roadmap_store: Path
    friction_store: Path | None

    @property
    def adr_schema(self) -> Path:
        """The record format, which the corpus directory carries."""
        return self.adr / ADR_SCHEMA_FILE

    @property
    def adr_audit_ledger(self) -> Path:
        """Where the decision audit's verdicts are remembered.

        Beside the records, and tracked: a verdict about decisions is a
        record about them, and it has to reach a clone rather than be
        re-argued there. cairn reads it; the skill writes it. The path
        is not a configuration key for the same reason the schema's is
        not — the corpus directory carries its own furniture.
        """
        return self.adr / ADR_AUDIT_LEDGER_FILE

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
            ConfigurationError: a value is not a string, or the roadmap
                provider is one this version does not know.
        """
        root = root.resolve()

        def resolved(section: str, key: str) -> Path:
            return _resolve(root, _value(document, section, key),
                            f"{section}.{key}")

        def optional(section: str, key: str) -> Path | None:
            value = _value(document, section, key)
            if value is None:
                return None
            return _resolve(root, value, f"{section}.{key}")

        provider = _value(document, "roadmap", "provider")
        if provider != ROADY:
            raise ConfigurationError(
                f"roadmap.provider is '{provider}'; this cairn knows "
                f"only '{ROADY}'"
            )
        return cls(
            root=root,
            adr=resolved("records", "adr"),
            areas=resolved("records", "areas"),
            principles=resolved("records", "principles"),
            slices=resolved("architecture", "slices"),
            traps=resolved("architecture", "traps"),
            roadmap_provider=provider,
            roadmap_store=resolved("roadmap", "store"),
            friction_store=optional("friction", "store"),
        )


def discover_root(start: Path) -> Path:
    """The repository ``start`` is about, found by walking up.

    Two markers stop the walk, whichever is met first: a directory
    holding ``.cairn/cairn.yml``, which *is* the repository, and a
    roadmap store's pointer, which names one. The second is what lets a
    command run from inside the board — where the task records the
    question is usually about actually live.

    A store inside its own repository needs no pointer: it holds
    neither marker, so the walk passes it and reaches the repository
    above.

    Args:
        start: where to look first; a directory, or a file in one.

    Returns:
        The repository root.

    Raises:
        ConfigurationError: neither marker anywhere above ``start``,
            naming what was looked for and where the search began; or a
            pointer that no longer resolves.
    """
    here = start.resolve()
    if here.is_file():
        here = here.parent
    for directory in (here, *here.parents):
        if configuration_file(directory).is_file():
            return directory
        pointed = link.read(directory)
        if pointed is not None:
            return _verified(directory, pointed)
    raise ConfigurationError(
        f"no {CONFIGURATION_DIRECTORY}/{CONFIGURATION_FILE}, and no "
        f"{CONFIGURATION_DIRECTORY}/{link.POINTER_FILE}, in {here} or "
        f"any directory above it; cairn reads the records of the "
        f"repository it is run in"
    )


def configuration_file(directory: Path) -> Path:
    """Where ``directory`` keeps a cairn file, if it keeps one."""
    return directory / CONFIGURATION_DIRECTORY / CONFIGURATION_FILE


def _verified(store: Path, repository: Path) -> Path:
    """``repository``, once it agrees that ``store`` is its store.

    A pointer is machine-local and nothing keeps it true: a checkout
    moves, is deleted, or is repointed at a different board. cairn
    cross-checks it against its own ``roadmap.store`` rather than
    trusting it, so a stale file fails here naming what to run instead
    of handing back a repository whose records are somebody else's.
    """
    path = link.pointer(store)
    repair = f"run '{link.REPAIR_COMMAND}' from the checkout to repair it"
    if not configuration_file(repository).is_file():
        raise ConfigurationError(
            f"{path} names {repository} as this store's repository, "
            f"and there is no {CONFIGURATION_DIRECTORY}/"
            f"{CONFIGURATION_FILE} there; {repair}"
        )
    declared = load(repository).roadmap_store
    if declared.resolve() != store.resolve():
        raise ConfigurationError(
            f"{path} names {repository} as this store's repository, "
            f"and that repository's roadmap store is {declared} "
            f"rather than {store}; {repair}"
        )
    return repository


def load(root: Path) -> Configuration:
    """Read ``root``'s configuration file into a :class:`Configuration`.

    Args:
        root: a repository root, as :func:`discover_root` returns one.

    Raises:
        ConfigurationError: the file is missing, will not parse, holds
            something other than a mapping, or declares a key or a
            provider this version does not know.
    """
    path = configuration_file(root)
    try:
        content = parse(path.read_text(encoding="utf-8"))
    except (OSError, MalformedDocument) as error:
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
    for section, keys in document.items():
        if section not in DEFAULTS:
            raise ConfigurationError(
                f"{path}: unknown section '{section}'; this cairn "
                f"reads {', '.join(sorted(DEFAULTS))}"
            )
        if keys is None:
            continue
        if not isinstance(keys, dict):
            raise ConfigurationError(
                f"{path}: '{section}' is not a mapping"
            )
        for key in keys:
            if key not in DEFAULTS[section]:
                raise ConfigurationError(
                    f"{path}: unknown key '{section}.{key}'; this "
                    f"cairn reads "
                    f"{', '.join(sorted(DEFAULTS[section]))}"
                )


def _value(document: dict, section: str, key: str):
    """What the document says, or what the default says instead."""
    declared = document.get(section) or {}
    value = declared.get(key) if isinstance(declared, dict) else None
    return DEFAULTS[section][key] if value is None else value


def _resolve(root: Path, value, name: str) -> Path:
    """One declared path, absolute and expanded."""
    if not isinstance(value, str):
        raise ConfigurationError(
            f"{name} is {value!r}; a path was expected"
        )
    path = Path(value).expanduser()
    return path if path.is_absolute() else root / path
