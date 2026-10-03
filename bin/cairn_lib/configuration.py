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

**The working directory is the only thing that says which repository.**
Never a stored path, a flag's default or an inferred sibling: a project
is worked by several worktrees at once, and every record cairn reads —
the decisions, the principles, the registries, the files it holds —
is a fact about one of them. A command that resolved to any tree but the
one it was run in would answer for somebody else's branch, and there
would be no error to notice. Outside a repository it refuses, which
includes the roadmap store: there is no project there to answer for.

``load`` reads that file into one frozen :class:`Configuration` of
absolute paths, which is what every loader is handed. An absent key
falls back to today's layout, so a nearly empty file works; an unknown
key is refused by name, because a silently ignored key makes a
misconfiguration look like a default.

**A relative path that leaves the checkout is read from the main
worktree.** One that stays inside — measured against the top of the
worktree holding the file, not against the file's directory — is that
worktree's own copy, on its branch. One that leaves it names something
every worktree shares, a store beside the checkout, so it is resolved
from the same place in the main worktree, which git lists first from
every one of them. Without that, a worktree a harness puts inside the
checkout, ``.claude/worktrees/<name>/``, reads ``../friction`` as a
directory beside itself that is not there. ``root`` is never moved:
only the paths are. An absolute path is untouched, and where git cannot
say — no git, no repository, a bare main — the checkout is its own
anchor, as it always was. roady follows the same rule for its store
with its own code.

git is asked only when a declared relative path leaves the root at
all, so a configuration that keeps everything inside costs no process;
``Configuration.of`` asks nothing and resolves what it is handed.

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
inside the tree would either silo per worktree or have to be tracked —
and the inbox is one per project, which is why a path leaving the
checkout is anchored at the main worktree. It has no default. A
project that records no friction leaves it unset and the friction
commands say so, rather than inventing a directory whose absence would
look like an empty inbox.

``toolchain.pins`` names the directories a pinned toolchain runs from —
where ``.fvmrc`` and the SDK it names live — and is what ``guard bash``
compares a Bash call against. It is the one key that is a list, because
a project pins per package and may hold two; and the one whose **order
means something**, because the first is what a refusal suggests when the
call itself names none of them. It is declared here rather than
discovered on disk for the reason every other location is: the guard
answers before every Bash call, and a scope that moved when a stray
marker file appeared would be a scope no commit records.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .documents import MalformedDocument, parse
from .errors import CairnError
from .repository import worktrees

# What marks a repository cairn can work on, and what the file is
# called inside it. The directory is its own marker: ``.cairn/`` is
# also where a second tool's configuration goes.
CONFIGURATION_DIRECTORY = ".cairn"
CONFIGURATION_FILE = "cairn.yml"

# The one roadmap tool this version knows. ``roadmap.provider`` is a
# named integration point rather than a dispatch table: there is one
# implementation, and a second one is what would say what an interface
# should look like.
ROADY = "roady"

# Every key, and what it means when the file leaves it out. A path is
# relative to the repository root unless it is absolute, and ``~``
# expands; one that leaves the checkout is read from the main worktree.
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
    "toolchain": {
        "pins": ["frontend", "mobile"],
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


class ConfigurationError(CairnError):
    """The configuration could not be read. The message is for the user."""


@dataclass(frozen=True)
class Anchor:
    """Where a relative path that leaves the checkout is read from.

    Args:
        checkout: the top of the worktree holding the root. A path
            "leaves the checkout" when it leaves this, not the root: a
            ``.cairn/`` below the top may name a directory elsewhere in
            its own worktree, and that is still the worktree's own copy.
        root: the root's place in the main worktree, which is what such
            a path is resolved against instead of the root.
    """

    checkout: Path
    root: Path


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
    toolchain_pins: tuple[Path, ...]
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
    def of(cls, root: Path, document: dict,
           anchor: Anchor | None = None) -> "Configuration":
        """One parsed configuration document, resolved against ``root``.

        Pure: it asks neither the disk nor git, which is what lets the
        guard read its pins without the anchor ``load`` would look up.

        Args:
            root: the repository the paths hang off.
            document: what the file held, already checked for keys the
                schema does not declare.
            anchor: where a relative path leaving the checkout is read
                from, or None to read every relative path from ``root``.

        Raises:
            ConfigurationError: a value is not a string, the toolchain
                pins are not a non-empty list of them, or the roadmap
                provider is one this version does not know.
        """
        root = root.resolve()

        def resolved(section: str, key: str) -> Path:
            return _resolve(root, _value(document, section, key),
                            f"{section}.{key}", anchor)

        def optional(section: str, key: str) -> Path | None:
            value = _value(document, section, key)
            if value is None:
                return None
            return _resolve(root, value, f"{section}.{key}", anchor)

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
            toolchain_pins=_resolve_each(
                root, _value(document, "toolchain", "pins"),
                "toolchain.pins", anchor),
            roadmap_provider=provider,
            roadmap_store=resolved("roadmap", "store"),
            friction_store=optional("friction", "store"),
        )


def discover_root(start: Path) -> Path:
    """The repository ``start`` sits in, found by walking up.

    Args:
        start: where to look first; a directory, or a file in one.

    Returns:
        The first directory at or above ``start`` holding
        ``.cairn/cairn.yml``.

    Raises:
        ConfigurationError: no such directory, naming what was looked
            for and where the search began.
    """
    here = start.resolve()
    if here.is_file():
        here = here.parent
    for directory in (here, *here.parents):
        if configuration_file(directory).is_file():
            return directory
    raise ConfigurationError(
        f"no {CONFIGURATION_DIRECTORY}/{CONFIGURATION_FILE} in "
        f"{here} or any directory above it; cairn reads the records "
        f"of the repository it is run in"
    )


def configuration_file(directory: Path) -> Path:
    """Where ``directory`` keeps a cairn file, if it keeps one."""
    return directory / CONFIGURATION_DIRECTORY / CONFIGURATION_FILE


def load(root: Path) -> Configuration:
    """Read ``root``'s configuration file into a :class:`Configuration`.

    A relative path leaving the checkout is anchored at the main
    worktree; see the module docstring.

    Args:
        root: a repository root, as :func:`discover_root` returns one.

    Raises:
        ConfigurationError: the file is missing, will not parse, holds
            something other than a mapping, or declares a key or a
            provider this version does not know.
    """
    document = read_document(root)
    return Configuration.of(root, document,
                            _anchor(root.resolve(), document))


def read_document(root: Path) -> dict:
    """``root``'s configuration file, parsed and checked for keys.

    The half of :func:`load` that reads; what it returns is what
    :meth:`Configuration.of` resolves.

    Raises:
        ConfigurationError: as :func:`load`.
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
    return content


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


def _resolve_each(root: Path, value, name: str,
                  anchor: Anchor | None) -> tuple[Path, ...]:
    """One declared list of paths, resolved in the order it was written.

    Empty is refused rather than read as "no directory is pinned": a
    guard with nothing to compare against would refuse every call with
    a sentence naming nowhere, and a project that wants no guard removes
    the hook instead.
    """
    if not isinstance(value, list) or not value:
        raise ConfigurationError(
            f"{name} is {value!r}; a non-empty list of paths was "
            f"expected"
        )
    return tuple(_resolve(root, item, name, anchor) for item in value)


def _resolve(root: Path, value, name: str, anchor: Anchor | None) -> Path:
    """One declared path, absolute and expanded.

    A relative one leaving the anchor's checkout hangs off the anchor's
    root instead of ``root``. The ``..`` it was written with is kept, as
    it is for one that stays.
    """
    if not isinstance(value, str):
        raise ConfigurationError(
            f"{name} is {value!r}; a path was expected"
        )
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    if anchor is not None and not _inside(root / path, anchor.checkout):
        return anchor.root / path
    return root / path


def _anchor(root: Path, document: dict) -> Anchor | None:
    """Where a path leaving ``root``'s checkout is read from, if any.

    None, and no git, when no declared relative path leaves ``root``.
    None as well when git cannot say: no git, no repository, a bare
    main, or a root no listed worktree holds — each resolves as it
    always did, from the root.
    """
    if not any(not _inside(root / value, root)
               for value in _relative_values(document)):
        return None
    try:
        listed = worktrees(root)
    except CairnError:
        return None
    checkout = listed.holding(root)
    if listed.main is None or checkout is None:
        return None
    return Anchor(checkout=checkout,
                  root=listed.counterpart(root, listed.main))


def _relative_values(document: dict) -> tuple[str, ...]:
    """Every relative path the document declares, defaults included.

    A value that is not a string is left to :meth:`Configuration.of`,
    which refuses it by name.
    """
    found: list[str] = []
    for section, keys in DEFAULTS.items():
        for key in keys:
            value = _value(document, section, key)
            items = value if isinstance(value, list) else [value]
            found.extend(item for item in items if isinstance(item, str)
                         and not Path(item).expanduser().is_absolute())
    return tuple(found)


def _inside(path: Path, directory: Path) -> bool:
    """Whether ``path``, its ``..`` collapsed, is ``directory`` or in it.

    Lexical, because a store nobody has created yet still has an
    answer, and resolving a symlink would ask the disk.
    """
    return Path(os.path.normpath(path)).is_relative_to(directory)
