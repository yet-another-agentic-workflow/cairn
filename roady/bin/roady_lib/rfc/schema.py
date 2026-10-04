"""The ``rfc:`` section of the store's ``schema.yml``, as data.

The store carries its own format, so the fields an RFC header has,
their order, the closed sets, the option bounds, the flow and the body's
headings are read from there rather than kept here. What stays in code
is what a value *means*: that ``accepted`` needs an answer, that
``human`` is the maintainer's kind. Those are ``checking.py``'s.

A structure is a mapping inside the header — an option, a reviewer, the
answer — and is found by the type that names it: a field of type
``list<option>`` holds mappings read against the section's ``option:``.

It refuses, naming the key it wanted, whenever the section does not
declare what a reader needs: half a format read as a whole one would
pass every RFC it cannot describe.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .errors import RfcError

SCHEMA_FILE = "schema.yml"
SECTION = "rfc"

# The two files an RFC directory holds, as the section names them.
META_FILE = "00-meta.yml"
BODY_FILE = "10-body.md"

# How a declared type is spelled: ``list<option>``, ``answer|null``.
_LIST_OPEN = "list<"
_LIST_CLOSE = ">"
_ALTERNATIVE = "|"
_NULL = "null"


@dataclass(frozen=True)
class Field:
    """One declared key of the header or of a structure inside it."""

    name: str
    type: str
    allowed: tuple[str, ...] = ()
    vocabulary: str | None = None
    warn_below: int | None = None
    warn_above: int | None = None

    @property
    def is_list(self) -> bool:
        return self.type.startswith(_LIST_OPEN)

    @property
    def element_type(self) -> str:
        """The type of one value: ``option`` for ``list<option>``,
        ``answer`` for ``answer|null``."""
        inner = self.type
        if self.is_list:
            inner = inner[len(_LIST_OPEN):].removesuffix(_LIST_CLOSE)
        return inner.split(_ALTERNATIVE)[0]

    @property
    def nullable(self) -> bool:
        return _NULL in self.type.split(_ALTERNATIVE)


@dataclass(frozen=True)
class Structure:
    """A mapping's declared keys: those it must carry, those it may."""

    name: str
    required: tuple[Field, ...]
    optional: tuple[Field, ...] = ()

    @property
    def fields(self) -> tuple[Field, ...]:
        return (*self.required, *self.optional)

    def field(self, name: str) -> Field | None:
        return next((found for found in self.fields
                     if found.name == name), None)


@dataclass(frozen=True)
class RfcSchema:
    """Everything the section declares, read once."""

    directory: str
    id_prefix: str
    vocabulary_file: str
    header: Structure
    structures: Mapping[str, Structure]
    body_sections: tuple[str, ...]
    flow: Mapping[str, tuple[str, ...]]

    def structure_of(self, field: Field) -> Structure | None:
        """The structure a field's values are read against, if any."""
        return self.structures.get(field.element_type)

    @property
    def vocabularies(self) -> tuple[str, ...]:
        """Every vocabulary key a field compares against, once each."""
        fields = [*self.header.fields,
                  *(field for structure in self.structures.values()
                    for field in structure.fields)]
        return tuple(dict.fromkeys(field.vocabulary for field in fields
                                   if field.vocabulary))


def rfc_schema(schema: dict) -> RfcSchema:
    """Read the ``rfc:`` section of a loaded ``schema.yml``.

    Args:
        schema: the whole document, as ``roadmap.schema.load_schema``
            returns it.

    Raises:
        RfcError: the section, or a key a reader needs, is not there.
    """
    section = _mapping_at(schema, SECTION)
    header = _structure(
        "header", _mapping_at(section, "required_files", META_FILE),
        ("required_files", META_FILE))
    return RfcSchema(
        directory=_text_at(section, "directory"),
        id_prefix=_text_at(section, "id_prefix"),
        vocabulary_file=_text_at(section, "vocabulary_file"),
        header=header,
        structures=_structures(section, header),
        body_sections=_list_at(section, "required_files", BODY_FILE,
                               "required_sections"),
        flow=_flow(section),
    )


def _structures(section: dict,
                header: Structure) -> dict[str, Structure]:
    """Every structure a field names by its type, at any depth.

    A reviewer's ``history`` holds structures of its own, so the
    structures a structure's fields name are read too.
    """
    found = {}
    waiting = list(header.fields)
    while waiting:
        name = waiting.pop(0).element_type
        if name in found or not isinstance(section.get(name), dict):
            continue
        found[name] = _structure(name, section[name], (name,))
        waiting.extend(found[name].fields)
    return found


def _structure(name: str, body: dict,
               where: tuple[str, ...]) -> Structure:
    """A structure from ``required_fields`` and ``optional_fields``.

    Args:
        name: what the structure is called.
        body: the mapping declaring its two lists of fields.
        where: the keys leading to ``body`` below the section, for a
            refusal to name.
    """
    required = body.get("required_fields")
    if not isinstance(required, dict):
        raise _missing(_named((*where, "required_fields")))
    optional = body.get("optional_fields") or {}
    if not isinstance(optional, dict):
        raise _wrong_shape(_named((*where, "optional_fields")),
                           "a mapping")
    return Structure(name, _fields(required), _fields(optional))


def _fields(declared: dict) -> tuple[Field, ...]:
    return tuple(_field(name, body or {})
                 for name, body in declared.items())


def _field(name: str, body: dict) -> Field:
    allowed = body.get("allowed") or ()
    return Field(
        name=str(name),
        type=str(body.get("type", "")),
        allowed=tuple(str(value) for value in allowed),
        vocabulary=body.get("vocabulary"),
        warn_below=body.get("warn_below"),
        warn_above=body.get("warn_above"),
    )


def _flow(section: dict) -> dict[str, tuple[str, ...]]:
    """The states each state may move to, as declared."""
    moves = _mapping_at(section, "flow", "moves")
    return {str(state): tuple(str(target) for target in targets or ())
            for state, targets in moves.items()}


def _mapping_at(document: dict, *keys: str) -> dict:
    found = _at(document, *keys)
    if not isinstance(found, dict):
        raise _wrong_shape(_named(keys), "a mapping")
    return found


def _list_at(document: dict, *keys: str) -> tuple[str, ...]:
    found = _at(document, *keys)
    if not isinstance(found, list):
        raise _wrong_shape(_named(keys), "a list")
    return tuple(str(item).strip() for item in found)


def _text_at(document: dict, key: str) -> str:
    found = _at(document, key)
    if not isinstance(found, str) or not found.strip():
        raise _wrong_shape(_named((key,)), "a name")
    return found.strip()


def _at(document: dict, *keys: str):
    """Walk down ``keys``, naming the first one that is not there."""
    found = document
    for depth, key in enumerate(keys, start=1):
        if not isinstance(found, dict) or key not in found:
            raise _missing(_named(keys[:depth]))
        found = found[key]
    return found


def _named(keys) -> str:
    """A key path as the refusal spells it, from the section down."""
    path = tuple(keys)
    if path[:1] != (SECTION,):
        path = (SECTION, *path)
    return " -> ".join(path)


def _missing(wanted: str) -> RfcError:
    return _refusal(f"{SCHEMA_FILE} declares no {wanted}")


def _wrong_shape(wanted: str, expected: str) -> RfcError:
    return _refusal(f"{SCHEMA_FILE}: {wanted} is not {expected}")


def _refusal(said: str) -> RfcError:
    """Every gap has one consequence, so every gap gets one wording."""
    return RfcError(
        f"{said}. An RFC cannot be read or written against a format "
        f"the store's schema does not describe"
    )
