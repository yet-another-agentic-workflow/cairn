"""Read the registries into the model. Nothing here writes.

The schema says where the registries are, so it is the one path this
module knows. Everything else follows from it: a registry is a
directory, every directory below it is a slice, and a slice is the
`meta.yml` inside it.

The traps are the second half, and they hang off a schema of their own —
a trap lives in the documentation rather than in a registry, so where to
look is a different question with a different answer. Reading them needs
the tracked file list, because a trap is looked for in what the
repository holds rather than in what is lying in the working tree.

A `meta.yml` that cannot be read does not stop the load. It is carried
beside the slices as an :class:`Unreadable`, so ``check`` can report it
and the rest of the registry is still checked.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

try:
    import yaml
except ImportError as error:  # pragma: no cover - environment problem
    raise SystemExit(
        "PyYAML is required. Install it with:\n"
        "  pip install pyyaml        (or: apt install python3-yaml)"
    ) from error

from ..configuration import Configuration
from .errors import ArchError
from .model import (
    Architecture,
    ApprovedException,
    Dependency,
    Registry,
    Slice,
    TrapFormat,
    Unreadable,
    Vocabulary,
)
from .traps import TRAP_KEY, load_traps

# What the two schemas are called in a message. The configuration says
# where they are; a finding still has to name which of them it is
# about, and "the schema" is not a file a reader can open.
SCHEMA_FILE = Path("doc") / "architecture" / "slices" / "schema.yml"

# The other format this group reads: where a trap may live, and what its
# block carries. A separate file because it is a separate record — a
# trap belongs to a document, not to a registry.
TRAP_SCHEMA_FILE = Path("doc") / "architecture" / "traps" / "schema.yml"

# What a slice directory holds. The schema describes the shape in prose
# (`slice_directory`); the file name itself lives here, the way the adr
# loader keeps its record-file globs.
META_FILE = "meta.yml"

# The keys of a registry declaration. A `registries:` entry without a
# directory is prose — the block carries its own `description` — so this
# is also how a registry is told from a paragraph.
_DIRECTORY = "directory"
_SOURCE_ROOTS = "source_roots"
_TEST_ROOTS = "test_roots"


def load_architecture(configuration: Configuration,
                      tracked: Sequence[str] = ()) -> Architecture:
    """Read every registry the schema declares, their slices and the traps.

    Args:
        configuration: where both schemas are, and which repository the
            registries they declare are read from.
        tracked: every path git tracks, repo-relative. Without it the
            traps come back empty, the same way the rules in ``check``
            that join against the file system say nothing without it.

    Returns:
        An :class:`Architecture` carrying the registries in declaration
        order, every slice in file order, every trap in file order, and
        the two vocabularies they were read against.

    Raises:
        ArchError: either schema is missing, will not parse, declares no
            registries, or names a directory that is not there.
    """
    root = configuration.root
    schema = read_yaml_mapping(configuration.slices)
    vocabulary = _vocabulary(schema)
    registries = _registries(root, schema)
    trap_format = _trap_format(read_yaml_mapping(configuration.traps))

    slices: list[Slice] = []
    unreadable: list[Unreadable] = []
    for registry in registries:
        _read_registry(root, registry, slices, unreadable)
    return Architecture(root=root, registries=registries,
                        slices=tuple(slices), vocabulary=vocabulary,
                        unreadable=tuple(unreadable),
                        traps=load_traps(root, tracked, trap_format),
                        trap_format=trap_format)


def read_yaml_mapping(path: Path) -> dict:
    """Parse one YAML file of a registry's into a mapping.

    The adr group has the same six lines. They are not shared, because
    what a caller gets on a broken file is the group's own error type,
    and a group that raised another group's error would report a slice
    problem as a decision problem.

    Args:
        path: the schema, or one slice's ``meta.yml``.

    Raises:
        ArchError: the file is missing, will not parse, or holds
            something other than a mapping.
    """
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ArchError(f"Cannot read {path}: {error}") from error
    if not isinstance(content, dict):
        raise ArchError(f"{path} does not contain a YAML mapping")
    return content


def load_vocabulary(configuration: Configuration) -> Vocabulary:
    """What the schema declares a slice may carry.

    Args:
        configuration: where the slice schema is.

    Raises:
        ArchError: the schema is missing, unparsable, or declares no
            slice.
    """
    return _vocabulary(read_yaml_mapping(configuration.slices))


def load_trap_format(configuration: Configuration) -> TrapFormat:
    """Where a trap may live, and what its block carries.

    Args:
        configuration: where the trap schema is.

    Raises:
        ArchError: the trap schema is missing, unparsable, or declares
            neither the block's fields nor where they are scanned for.
    """
    return _trap_format(read_yaml_mapping(configuration.traps))


def _trap_format(schema: dict) -> TrapFormat:
    """The trap schema as one vocabulary, read as data throughout."""
    fields = _mapping(schema, TRAP_KEY, TRAP_SCHEMA_FILE)
    required = _mapping(fields, "required_fields", TRAP_SCHEMA_FILE)
    optional = fields.get("optional_fields")
    scanned = _mapping(schema, "scanned", TRAP_SCHEMA_FILE)
    return TrapFormat(
        roots=_roots(scanned.get("roots")),
        exclusions=_declared(scanned.get("exclusions")),
        required_fields=tuple(required),
        optional_fields=tuple(optional if isinstance(optional, dict)
                              else {}),
    )


def _declared(value) -> tuple[str, ...]:
    """A block written as a mapping of glob to reason, or as a list.

    The exclusions carry the reason each one is there, which is the
    whole point of writing them down; a list of bare globs is read too,
    so the schema is not obliged to explain itself twice.
    """
    if isinstance(value, dict):
        return tuple(str(name).strip() for name in value)
    return _text_list(value)


def _vocabulary(schema: dict) -> Vocabulary:
    """The schema as one vocabulary, read as data throughout."""
    slice_fields = _mapping(schema, "slice")
    required = _mapping(slice_fields, "required_fields")
    optional = slice_fields.get("optional_fields")
    optional = optional if isinstance(optional, dict) else {}
    dependency = _mapping(_mapping(schema, "dependency"), "fields")
    exception = _mapping(_mapping(schema, "exception"), "fields")
    return Vocabulary(
        required_fields=tuple(required),
        optional_fields=tuple(optional),
        min_items=_min_items({**required, **optional}),
        dependency_fields=tuple(dependency),
        required_dependency_fields=_required(dependency),
        dependency_min_items=_min_items(dependency),
        exception_fields=tuple(exception),
        required_exception_fields=_required(exception),
    )


def _required(declared: dict) -> tuple[str, ...]:
    return tuple(name for name, body in declared.items()
                 if _body(body).get("required") is True)


def _min_items(declared: dict) -> dict[str, int]:
    return {name: _body(body)["min_items"]
            for name, body in declared.items()
            if isinstance(_body(body).get("min_items"), int)}


def _registries(root: Path, schema: dict) -> tuple[Registry, ...]:
    """Every registry the schema declares, in declaration order."""
    declared = _mapping(schema, "registries")
    found = tuple(_registry(name, body)
                  for name, body in declared.items()
                  if isinstance(body, dict) and _DIRECTORY in body)
    if not found:
        raise ArchError(f"{SCHEMA_FILE} declares no registries")
    for registry in found:
        if not (root / registry.directory).is_dir():
            raise ArchError(
                f"{SCHEMA_FILE} declares the {registry.name} registry in "
                f"{registry.directory}, which is not a directory")
    return found


def _registry(name: str, body: dict) -> Registry:
    return Registry(name=name,
                    directory=str(body[_DIRECTORY]).strip().rstrip("/"),
                    source_roots=_roots(body.get(_SOURCE_ROOTS)),
                    test_roots=_roots(body.get(_TEST_ROOTS)))


def _roots(value) -> tuple[str, ...]:
    return tuple(str(entry).strip().rstrip("/")
                 for entry in value or () if str(entry).strip())


def _read_registry(root: Path, registry: Registry, slices: list[Slice],
                   unreadable: list[Unreadable]) -> None:
    """Every directory below a registry is a slice; read each one."""
    base = root / registry.directory
    for directory in sorted(path for path in base.rglob("*")
                            if path.is_dir()):
        relative = directory.relative_to(root).as_posix()
        meta = directory / META_FILE
        if not meta.is_file():
            unreadable.append(Unreadable(
                f"{relative}/",
                f"no {META_FILE}; every directory in a registry is a "
                f"slice"))
            continue
        _read_slice(root, registry, meta, slices, unreadable)


def _read_slice(root: Path, registry: Registry, meta: Path,
                slices: list[Slice], unreadable: list[Unreadable]) -> None:
    relative = meta.relative_to(root).as_posix()
    try:
        parsed = yaml.safe_load(meta.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        unreadable.append(Unreadable(relative,
                                     f"will not parse: {error}"))
        return
    if not isinstance(parsed, dict):
        unreadable.append(Unreadable(relative, "is not a YAML mapping"))
        return
    slices.append(_slice(parsed, relative, registry,
                         _parent_id(root, meta, registry)))


def _parent_id(root: Path, meta: Path, registry: Registry) -> str | None:
    """The enclosing slice's id, or ``None`` for a top-level slice.

    Parenthood is directory nesting and nothing else: a slice directory
    sitting inside another slice directory is its child.
    """
    parent = meta.parent.parent
    if parent == root / registry.directory:
        return None
    return parent.name


def _slice(parsed: dict, relative: str, registry: Registry,
           parent_id: str | None) -> Slice:
    return Slice(
        id=_text(parsed.get("id")),
        title=_text(parsed.get("title")),
        owns=_text_list(parsed.get("owns")),
        may_depend_on=_dependencies(parsed.get("may_depend_on")),
        approved_exceptions=_exceptions(
            parsed.get("approved_exceptions")),
        doc=_text_list(parsed.get("doc")),
        registry=registry.name,
        parent_id=parent_id,
        path=relative,
        fields=parsed,
    )


def _dependencies(value) -> tuple[Dependency, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(Dependency(slice_id=_text(entry.get("slice")),
                            via=_text_list(entry.get("via")),
                            why=_text(entry.get("why")),
                            fields=entry)
                 for entry in value if isinstance(entry, dict))


def _exceptions(value) -> tuple[ApprovedException, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(ApprovedException(imported=_text(entry.get("import")),
                                   why=_text(entry.get("why")),
                                   origin=_optional_text(
                                       entry.get("from")),
                                   fields=entry)
                 for entry in value if isinstance(entry, dict))


def _body(declared) -> dict:
    """One field's declaration; a schema that wrote a scalar declares
    nothing about it rather than breaking the read."""
    return declared if isinstance(declared, dict) else {}


def _mapping(document: dict, key: str, source: Path = SCHEMA_FILE) -> dict:
    """One nested mapping, naming the schema when it is not there."""
    found = document.get(key)
    if not isinstance(found, dict):
        raise ArchError(f"{source} declares no {key} mapping")
    return found


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _optional_text(value) -> str | None:
    return _text(value) or None


def _text_list(value) -> tuple[str, ...]:
    """A YAML list of scalars, tolerating a null or a bare string."""
    if value is None:
        return ()
    if isinstance(value, str):
        return (_text(value),)
    if isinstance(value, list):
        return tuple(_text(entry) for entry in value if _text(entry))
    return ()
