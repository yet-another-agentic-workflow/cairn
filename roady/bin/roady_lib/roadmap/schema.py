"""Read ``schema.yml``, and refuse when it does not declare the shape.

``schema.yml`` is the roadmap's own declaration of what a task looks
like: the order the metadata fields are written in, the type of each,
the five headings a description has, and the id prefixes. A tool that
creates a task reads that declaration instead of carrying a second copy
of it — two copies drift, and the copy nobody notices is the wrong one.

PyYAML's mappings come back as ``dict``, which keeps document order, so
"the order the schema declares" is a fact this module can answer rather
than one it has to be told.

Every accessor names the key it wanted when the key is not there. Half a
metadata file is worse than none, because the half that is there looks
complete.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from .loading import RoadmapError, read_yaml_mapping

SCHEMA_FILE = "schema.yml"

# The two files a new task arrives as, as schema.yml names them.
META_FILE = "00-meta.yml"
DESCRIPTION_FILE = "10-description.md"

# The declared types whose empty value is ``[]`` rather than nothing:
# ``list<string>``, ``list<task_id>``.
_LIST_TYPE = "list<"


@dataclass(frozen=True)
class MetaFields:
    """The fields ``00-meta.yml`` declares, in declaration order.

    ``required`` is the order every metadata file in this roadmap is
    written in. ``optional`` is what a task may also carry, and which
    of them a new task starts with is the creating tool's decision, not
    the schema's.
    """

    required: tuple[str, ...]
    optional: tuple[str, ...]
    types: Mapping[str, str]

    def is_list(self, field: str) -> bool:
        """Is this field's empty value ``[]``?

        Args:
            field: a declared field name; one this schema does not
                declare is not a list.
        """
        return self.types.get(field, "").startswith(_LIST_TYPE)


def load_schema(root: Path) -> dict:
    """Read the roadmap's schema declaration.

    Args:
        root: the roadmap directory, the one holding ``schema.yml``.

    Returns:
        The whole document, in the order it was written.

    Raises:
        RoadmapError: the file is missing, unreadable, or not a mapping.
    """
    return read_yaml_mapping(root / SCHEMA_FILE)


def meta_fields(schema: dict) -> MetaFields:
    """What a task's metadata file has to contain, and in which order.

    Args:
        schema: a loaded schema document.

    Returns:
        The required and optional field names in declaration order, and
        each field's declared type.

    Raises:
        RoadmapError: the schema does not declare the task metadata
            file's fields.
    """
    required = _mapping_at(schema, "task", "required_files", META_FILE,
                           "required_fields")
    optional = _mapping_at(schema, "task", "required_files", META_FILE,
                           "optional_fields")
    declared = (*required.items(), *optional.items())
    return MetaFields(
        required=tuple(required),
        optional=tuple(optional),
        types={name: _declared_type(body) for name, body in declared},
    )


def description_sections(schema: dict) -> tuple[str, ...]:
    """The headings a task description has, in order.

    Args:
        schema: a loaded schema document.

    Raises:
        RoadmapError: the schema does not declare them.
    """
    return _list_at(schema, "files", DESCRIPTION_FILE,
                    "required_sections")


def id_prefixes(schema: dict) -> tuple[str, ...]:
    """The letters a task id can start with, in declaration order.

    Args:
        schema: a loaded schema document.

    Returns:
        One letter per kind of task. The ``legacy`` entry declares a
        field rather than a prefix and is not a kind a task can be
        created as, so it is not here.

    Raises:
        RoadmapError: the schema declares no id with a prefix.
    """
    declared = _mapping_at(schema, "ids")
    found = tuple(body["prefix"] for body in declared.values()
                  if isinstance(body, dict) and "prefix" in body)
    if not found:
        raise _missing("ids -> <kind> -> prefix")
    return found


def _declared_type(body) -> str:
    """The ``type:`` a field declares, or "" when it declares none."""
    return str(body.get("type", "")) if isinstance(body, dict) else ""


def _mapping_at(schema: dict, *keys: str) -> dict:
    found = _at(schema, *keys)
    if not isinstance(found, dict):
        raise _wrong_shape(" -> ".join(keys), "a mapping")
    return found


def _list_at(schema: dict, *keys: str) -> tuple[str, ...]:
    found = _at(schema, *keys)
    if not isinstance(found, list):
        raise _wrong_shape(" -> ".join(keys), "a list")
    return tuple(str(item).strip() for item in found)


def _at(schema: dict, *keys: str):
    """Walk down ``keys``, naming the first one that is not there."""
    found = schema
    for depth, key in enumerate(keys, start=1):
        if not isinstance(found, dict) or key not in found:
            raise _missing(" -> ".join(keys[:depth]))
        found = found[key]
    return found


def _missing(wanted: str) -> RoadmapError:
    return _refusal(f"{SCHEMA_FILE} declares no {wanted}")


def _wrong_shape(wanted: str, expected: str) -> RoadmapError:
    return _refusal(f"{SCHEMA_FILE}: {wanted} is not {expected}")


def _refusal(said: str) -> RoadmapError:
    """Every gap has one consequence, so every gap gets one wording."""
    return RoadmapError(
        f"{said}. A task cannot be written from a shape the schema does "
        f"not describe"
    )
