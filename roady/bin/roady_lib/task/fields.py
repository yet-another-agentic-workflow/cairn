"""Write one top-level field of a metadata file, and nothing else.

``00-meta.yml`` is where a task's status and its milestone live, so a
tool that moves a task through its lifecycle or places it in a release
has to write one of those lines. It is a line edit rather than a YAML
round trip: PyYAML would reflow every ``>-`` block scalar, lose the
field order the file was written in, and touch twenty lines to change
one — a diff nobody can review for a change nobody can see. An RFC's
``state`` is written the same way, which is why a refusal here says "a
record's" rather than "a task's".

The line form is measured rather than assumed: every metadata file in
this roadmap carries each of its fields once, unquoted, at the top
level. When a file does not, this refuses instead of guessing which
line was meant.
"""

from __future__ import annotations

import re
from pathlib import Path

from .errors import TaskError

# The value that empties a field. A task arrives with ``milestone:`` and
# nothing after it, so clearing one has to write that line back exactly
# — a trailing space would be a diff with nothing in it.
EMPTY = ""


def set_status(meta_path: Path, status: str) -> str:
    """Replace the status in one metadata file.

    Args:
        meta_path: the task's ``00-meta.yml``.
        status: the status to write, as ``schema.yml`` spells it.

    Returns:
        The status the file held, so that a caller can report the
        transition it just made.

    Raises:
        TaskError: the file does not hold exactly one top-level
            ``status:`` line.
        OSError: the file could not be read or written.
    """
    return set_field(meta_path, "status", status)


def set_field(meta_path: Path, key: str, value: str) -> str:
    """Replace one top-level scalar field in one metadata file.

    Args:
        meta_path: the metadata file to edit.
        key: the field, as it is spelled at column zero.
        value: what to write after it, or ``EMPTY`` to leave the field
            with no value — which is how an unset field is written here.

    Returns:
        The value the file held, stripped, so that a caller can report
        the change it just made. A field with no value answers ``""``.

    Raises:
        TaskError: the file does not hold exactly one top-level line
            for that key.
        OSError: the file could not be read or written.
    """
    text = meta_path.read_text(encoding="utf-8")
    previous, edited = _replaced(meta_path, text, key, value)
    meta_path.write_text(edited, encoding="utf-8")
    return previous


def text_with_field(meta_path: Path, key: str, value: str) -> str:
    """The file's text with that field written. Nothing is written.

    What :func:`set_field` would put on disk, so that a command with
    several files to change can answer every refusal before it writes
    the first one.

    Args:
        meta_path: the metadata file to read.
        key: the field, as it is spelled at column zero.
        value: what to write after it, or ``EMPTY`` for no value.

    Returns:
        The whole file, edited.

    Raises:
        TaskError: the file does not hold exactly one top-level line
            for that key.
        OSError: the file could not be read.
    """
    text = meta_path.read_text(encoding="utf-8")
    _, edited = _replaced(meta_path, text, key, value)
    return edited


def _replaced(meta_path: Path, text: str, key: str,
              value: str) -> tuple[str, str]:
    """The value the field held, and the whole file with the new one."""
    pattern = _field_line(key)
    _refuse_unless_one_line(meta_path, text, key, pattern)
    found = pattern.search(text)
    previous = found.group("value").strip()
    line = f"{key}: {value}" if value else f"{key}:"
    return previous, f"{text[:found.start()]}{line}{text[found.end():]}"


def _field_line(key: str) -> re.Pattern:
    """A top-level ``<key>:`` line: the key at column zero, then its
    value. Indented occurrences belong to some other mapping and are not
    it."""
    return re.compile(rf"^{re.escape(key)}:(?P<value>[^\n]*)$",
                      re.MULTILINE)


def _refuse_unless_one_line(meta_path: Path, text: str, key: str,
                            pattern: re.Pattern) -> None:
    """A field this tool cannot locate is one it must not write."""
    lines = pattern.findall(text)
    if len(lines) == 1:
        return
    if not lines:
        raise TaskError(
            f"{meta_path} has no top-level '{key}:' line; a record's "
            f"{key} lives there and nowhere else"
        )
    raise TaskError(
        f"{meta_path} has {len(lines)} top-level '{key}:' lines; "
        f"which one is the record's is not this tool's to guess"
    )
