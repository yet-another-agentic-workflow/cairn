"""Read the record directories into the model. Nothing here writes.

A record is YAML frontmatter and then prose. Both halves are kept: the
frontmatter parsed, so a query can filter on it; the frontmatter *text*,
because the derived-edges line inside it is a comment and a parser drops
comments; and the body, because the claim scan reads it.

A file that cannot be read as a record does not stop the load. It is
carried beside the records as an :class:`Unreadable`, so ``check`` can
report it and every other command can still answer with a warning
attached — a corpus that refuses to load has nothing to say about the
one file that broke it.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

try:
    import yaml
except ImportError as error:  # pragma: no cover - environment problem
    raise SystemExit(
        "PyYAML is required. Install it with:\n"
        "  pip install pyyaml        (or: apt install python3-yaml)"
    ) from error

from ..configuration import Configuration
from .errors import AdrError
from .model import (
    Alternative,
    Claim,
    Corpus,
    Record,
    Reference,
    Unreadable,
    Vocabulary,
)

# What the two documents are called in a message. The configuration
# says where they are; a finding still has to name which one it is
# about, and "the schema" is not a file a reader can open.
SCHEMA_FILE = Path("doc") / "adr" / "schema.yml"
AREAS_FILE = Path("doc") / "areas.yml"

# ``repository.decisions.filename_pattern`` is ``<NNNN>-<slug>.md`` and
# the principles' is ``<PNNN>-<slug>.md`` — a description of a name
# rather than a glob, so the globs live here. They are also what keeps
# ``00-RULES.md``, ``README.md`` and ``schema.yml`` out of the corpus.
DECISION_FILES = "[0-9][0-9][0-9][0-9]-*.md"
PRINCIPLE_FILES = "P[0-9][0-9][0-9]-*.md"

# The line that opens and closes YAML frontmatter.
FRONTMATTER_FENCE = "---"


def load_corpus(configuration: Configuration) -> Corpus:
    """Read every decision and principle the configuration points at.

    Args:
        configuration: where the corpus, the schema and the areas are.

    Returns:
        A :class:`Corpus` keyed by record id, decisions first, each
        directory in file-name order.

    Raises:
        AdrError: the schema or the area file is missing, or one of the
            two record directories is not there.
    """
    root = configuration.root
    schema = read_yaml_mapping(configuration.adr_schema)
    vocabulary = _vocabulary(configuration, schema,
                             read_yaml_mapping(configuration.areas))
    directories = _record_directories(configuration)

    records: dict[str, Record] = {}
    unreadable: list[Unreadable] = []
    for kind, (directory, pattern) in directories.items():
        for path in sorted(directory.glob(pattern)):
            _read_into(records, unreadable, path, kind, root, vocabulary)
    return Corpus(root=root, records=records, vocabulary=vocabulary,
                  unreadable=tuple(unreadable))


def load_vocabulary(configuration: Configuration) -> Vocabulary:
    """Read what the schema and the area file declare.

    Args:
        configuration: where those two documents are.

    Returns:
        The field names, the enums, the claim shape, the edge kinds and
        the areas — everything ``check`` would otherwise restate in
        code.

    Raises:
        AdrError: either file is missing, unparsable, or does not hold
            the mapping it is read for.
    """
    return _vocabulary(configuration,
                       read_yaml_mapping(configuration.adr_schema),
                       read_yaml_mapping(configuration.areas))


def _vocabulary(configuration: Configuration, schema: dict,
                areas: dict) -> Vocabulary:
    """The two documents as one vocabulary, read as data throughout."""
    record = _mapping(schema, SCHEMA_FILE, "record")
    required = _mapping(record, SCHEMA_FILE, "required_fields")
    by_kind = _mapping(record, SCHEMA_FILE, "fields_by_kind")
    optional = _mapping(record, SCHEMA_FILE, "optional_fields")
    claim = _mapping(schema, SCHEMA_FILE, "claim")
    claim_fields = _mapping(claim, SCHEMA_FILE, "fields")
    edges = _mapping(schema, SCHEMA_FILE, "edges")
    declared = {**required, **by_kind, **optional}
    return Vocabulary(
        required_fields=tuple(required),
        optional_fields=tuple(optional),
        directories=_record_locations(configuration),
        kind_fields={name: _text(_body(body).get("applies_to"))
                     for name, body in by_kind.items()},
        required_kind_fields=tuple(
            name for name, body in by_kind.items()
            if _body(body).get("required") is True),
        allowed={name: tuple(_text(value)
                             for value in _body(body)["allowed"])
                 for name, body in declared.items()
                 if isinstance(_body(body).get("allowed"), list)},
        types={name: _text(_body(body).get("type"))
               for name, body in declared.items()},
        min_items={name: _body(body)["min_items"]
                   for name, body in declared.items()
                   if isinstance(_body(body).get("min_items"), int)},
        claim_fields=tuple(claim_fields),
        required_claim_fields=tuple(
            name for name, body in claim_fields.items()
            if _body(body).get("required") is True),
        claim_kinds=tuple(
            _text(value)
            for value in _body(claim_fields.get("kind")).get("allowed")
            or ()),
        claim_id_pattern=_text(_body(claim_fields.get("id"))
                               .get("pattern")),
        edge_kinds=tuple(_text(kind)
                         for kind in edges.get("kinds") or ()),
        areas=tuple(_mapping(areas, AREAS_FILE, "areas")),
    )


def read_yaml_mapping(path: Path) -> dict:
    """Parse one YAML file of the corpus's into a mapping.

    Args:
        path: the schema, or the area vocabulary.

    Raises:
        AdrError: the file is missing, will not parse, or holds
            something other than a mapping.
    """
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise AdrError(f"Cannot read {path}: {error}") from error
    if not isinstance(content, dict):
        raise AdrError(f"{path} does not contain a YAML mapping")
    return content


def split_frontmatter(text: str) -> tuple[str, str] | None:
    """Cut a record file into its frontmatter and its prose.

    Args:
        text: the whole file.

    Returns:
        The frontmatter without its fences, and the body below it, or
        ``None`` when the file does not open with a fence and close it
        again.
    """
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != FRONTMATTER_FENCE:
        return None
    for index in range(1, len(lines)):
        if lines[index].strip() == FRONTMATTER_FENCE:
            return "".join(lines[1:index]), "".join(lines[index + 1:])
    return None


def _record_directories(
        configuration: Configuration) -> dict[str, tuple[Path, str]]:
    """Where each kind of record lives, and what its files are called.

    The directories come from the configuration, which is where a
    project says what it keeps and where; only the file-name globs are
    this module's.
    """
    found = {}
    for kind, pattern in (("decision", DECISION_FILES),
                          ("principle", PRINCIPLE_FILES)):
        directory = _record_directory(configuration, kind)
        if not directory.is_dir():
            raise AdrError(
                f"the configuration puts {kind} records in "
                f"{configuration.relative(directory)}, which is not a "
                f"directory"
            )
        found[kind] = (directory, pattern)
    return found


def _record_directory(configuration: Configuration, kind: str) -> Path:
    """The directory one kind of record sits in."""
    return (configuration.adr if kind == "decision"
            else configuration.principles)


def _record_locations(configuration: Configuration) -> dict[str, str]:
    """Where each kind lives, as a record's own path spells it.

    Repo-relative and without a trailing slash, so that ``check`` can
    compare a record's directory against it.
    """
    return {kind: configuration.relative(
                _record_directory(configuration, kind))
            for kind in ("decision", "principle")}


def _read_into(records: dict[str, Record],
               unreadable: list[Unreadable], path: Path,
               kind: str, root: Path, vocabulary: Vocabulary) -> None:
    """Read one file, into the corpus or into the unreadable list."""
    relative = path.relative_to(root).as_posix()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        unreadable.append(Unreadable(relative, str(error)))
        return

    halves = split_frontmatter(text)
    if halves is None:
        unreadable.append(Unreadable(relative, "no YAML frontmatter"))
        return
    frontmatter_text, body = halves
    try:
        parsed = yaml.safe_load(frontmatter_text)
    except yaml.YAMLError as error:
        unreadable.append(Unreadable(relative,
                                     f"frontmatter will not parse: "
                                     f"{error}"))
        return
    if not isinstance(parsed, dict):
        unreadable.append(Unreadable(relative,
                                     "frontmatter is not a mapping"))
        return

    record = _build_record(parsed, frontmatter_text, body, relative,
                           kind, vocabulary)
    if not record.id:
        unreadable.append(Unreadable(relative,
                                     "frontmatter declares no id"))
        return
    if record.id in records:
        unreadable.append(Unreadable(
            relative,
            f"id '{record.id}' is already claimed by "
            f"{records[record.id].path}"))
        return
    records[record.id] = record


def _build_record(parsed: dict, frontmatter_text: str, body: str,
                  relative: str, kind: str,
                  vocabulary: Vocabulary) -> Record:
    """One parsed frontmatter as a record.

    ``kind`` is the directory's, used only when the record declares
    none: a file with no ``kind:`` still has to be reported against the
    rules of the directory it sits in.
    """
    return Record(
        id=_text(parsed.get("id")),
        kind=_text(parsed.get("kind")) or kind,
        title=_text(parsed.get("title")),
        area=_text(parsed.get("area")),
        status=_text(parsed.get("status")),
        decided=_text(parsed.get("decided")),
        binds=_text_list(parsed.get("binds")),
        rationale=_claims(parsed.get("rationale")),
        alternatives=_alternatives(parsed.get("alternatives")),
        edges={edge: _references(parsed.get(edge))
               for edge in vocabulary.edge_kinds},
        built=_optional_text(parsed.get("built")),
        built_note=_optional_text(parsed.get("built_note")),
        revised=_text_list(parsed.get("revised")),
        detail=_text_list(parsed.get("detail")),
        path=relative,
        frontmatter=parsed,
        frontmatter_text=frontmatter_text,
        body=body,
    )


def _claims(value) -> tuple[Claim, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(_claim(entry) for entry in value
                 if isinstance(entry, dict))


def _claim(entry: dict) -> Claim:
    return Claim(
        id=_text(entry.get("id")),
        kind=_text(entry.get("kind")),
        claim=_text(entry.get("claim")),
        evidence=_optional_text(entry.get("evidence")),
        owner=_optional_text(entry.get("owner")),
        fields=entry,
    )


def _alternatives(value) -> tuple[Alternative, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(Alternative(name=_text(entry.get("name")),
                             rejected_because=_text(
                                 entry.get("rejected_because")))
                 for entry in value if isinstance(entry, dict))


def _references(value) -> tuple[Reference, ...]:
    return tuple(Reference.parse(item) for item in _text_list(value))


def _body(declared) -> dict:
    """One field's declaration; a schema that wrote a scalar declares
    nothing about it rather than breaking the read."""
    return declared if isinstance(declared, dict) else {}


def _mapping(document: dict, source: Path, key: str) -> dict:
    """One nested mapping, naming the file when it is not there."""
    found = document.get(key)
    if not isinstance(found, dict):
        raise AdrError(f"{source} declares no {key} mapping")
    return found


def _text(value) -> str:
    """A scalar as text; a date keeps the form it was written in."""
    if value is None:
        return ""
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


def _optional_text(value) -> str | None:
    text = _text(value)
    return text or None


def _text_list(value) -> tuple[str, ...]:
    """A YAML list of scalars, tolerating a null or a bare string."""
    if value is None:
        return ()
    if isinstance(value, (str, date)):
        return (_text(value),)
    if isinstance(value, list):
        return tuple(_text(item) for item in value if _text(item))
    return ()
