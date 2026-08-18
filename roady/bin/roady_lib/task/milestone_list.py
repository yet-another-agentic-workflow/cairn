"""One id's place in a milestone's ``tasks:`` list, as a line edit.

That list is where a milestone records the sequence its tasks run in,
and the sequence outranks every score (``schema.yml``). Two of the six
lists here carry section comments — *"# the daily toil, in the order it
stops hurting"* — which are the record of why the order is what it is,
and a PyYAML round trip would delete them without a word. So this edits
lines, as ``fields.py`` does, and for the same reason.

Everything here is ``str -> str`` and touches no disk, so the anchor
rules, the indentation and the comments are tested against literal YAML
with no repository at all.

The insertion is anchored on an **entry** rather than on the ``tasks:``
key, which is what keeps a section comment attached to the block it
labels: a leading comment stays above what ``--first`` inserts, and
``--after`` lands above a comment that follows its anchor, which is the
comment for the next section.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import TaskError

# Where an id goes, relative to the ids already listed.
AFTER = "after"
BEFORE = "before"
FIRST = "first"
LAST = "last"

# The positions that are relative to another task.
ANCHORED = (AFTER, BEFORE)

# The key the list hangs off, at column zero.
TASKS_KEY = "tasks"

# What an entry is indented by when there is none to copy from.
DEFAULT_INDENT = "  "

_KEY_LINE = re.compile(rf"^{TASKS_KEY}:(?P<rest>[^\n]*)$")
_ENTRY_LINE = re.compile(r"^(?P<indent>[ \t]+)-\s+(?P<value>\S+)\s*$")
_COMMENT_LINE = re.compile(r"^\s*(#.*)?$")


@dataclass(frozen=True)
class Position:
    """Where an id goes in the list, as the command line asked for it.

    ``anchor`` is the task the placement is relative to, and is empty
    for :data:`FIRST` and :data:`LAST`, which are relative to the list
    itself.
    """

    kind: str
    anchor: str = ""

    @property
    def description(self) -> str:
        """The position as a reader would say it: ``after F026``."""
        if self.kind in ANCHORED:
            return f"{self.kind} {self.anchor}"
        return self.kind


def entries(text: str) -> tuple[str, ...]:
    """The ids the list holds, in the order it holds them.

    Args:
        text: a milestone's ``meta.yml``.

    Returns:
        One id per entry line. Empty when the list is empty.

    Raises:
        TaskError: the file does not hold exactly one top-level
            ``tasks:`` key, or holds it as an inline list.
    """
    lines = text.split("\n")
    start = _block_start(lines)
    return tuple(value for _, _, value in _entries(lines, start))


def insert(text: str, task_id: str, position: Position) -> str:
    """Put an id into the list, at the place the position names.

    Args:
        text: a milestone's ``meta.yml``.
        task_id: the id to insert, as the roadmap spells it.
        position: where it goes.

    Returns:
        The file's text with one line added and nothing else changed.
        The new entry copies the indentation of the entry it is
        anchored to, so the file's own style is kept rather than a
        constant being assumed.

    Raises:
        TaskError: the list already holds the id, the anchor is not in
            it, or the file is not shaped like a list this can edit.
    """
    lines = text.split("\n")
    start = _block_start(lines)
    found = _entries(lines, start)
    _refuse_a_second_entry(task_id, found)
    index, indent = _placement(found, position, start)
    lines.insert(index, f"{indent}- {task_id}")
    return "\n".join(lines)


def remove(text: str, task_id: str) -> str:
    """Take an id out of the list, and leave everything else alone.

    A comment left labelling a section that is now empty is the
    maintainer's to tidy: a tool that guessed which comments belong to
    which entry would be the YAML round trip by another route.

    Args:
        text: a milestone's ``meta.yml``.
        task_id: the id to remove.

    Returns:
        The file's text with that one entry line gone. Unchanged when
        the list does not hold the id — removing what is not there is
        the state being asked for, not a failure.

    Raises:
        TaskError: the file is not shaped like a list this can edit.
    """
    lines = text.split("\n")
    start = _block_start(lines)
    for index, _, value in _entries(lines, start):
        if value == task_id:
            del lines[index]
            return "\n".join(lines)
    return text


def _block_start(lines: list[str]) -> int:
    """The line after the ``tasks:`` key, where its entries begin."""
    found = [index for index, line in enumerate(lines)
             if _KEY_LINE.match(line)]
    if len(found) != 1:
        raise TaskError(
            f"the milestone has {len(found)} top-level '{TASKS_KEY}:' "
            f"lines; which one holds the order is not this tool's to "
            f"guess"
        )
    index = found[0]
    rest = _KEY_LINE.match(lines[index]).group("rest")
    if not _COMMENT_LINE.match(rest):
        raise TaskError(
            f"the milestone holds '{TASKS_KEY}:' as '{rest.strip()}' "
            f"on one line; an entry per line is the shape this edits"
        )
    return index + 1


def _entries(lines: list[str],
             start: int) -> tuple[tuple[int, str, str], ...]:
    """Every entry in the block: its line number, indent and id.

    The block ends at the next key at column zero, so a list that runs
    to the end of the file needs no special case.
    """
    found = []
    for index in range(start, len(lines)):
        line = lines[index]
        if line and not line[0].isspace():
            break
        match = _ENTRY_LINE.match(line)
        if match:
            found.append((index, match.group("indent"),
                          match.group("value")))
    return tuple(found)


def _refuse_a_second_entry(task_id: str,
                           found: tuple[tuple[int, str, str], ...]
                           ) -> None:
    """One id, one place in the order. Two would be two positions."""
    if any(value == task_id for _, _, value in found):
        raise TaskError(
            f"the milestone already lists {task_id}; an id holds one "
            f"position in the order"
        )


def _placement(found: tuple[tuple[int, str, str], ...],
               position: Position, start: int) -> tuple[int, str]:
    """The line to insert at, and what to indent the new entry by.

    An empty list has no entry to anchor on, so every position that is
    not anchored means the same thing there: the first entry under the
    key, at the indentation the roadmap is written in.
    """
    if position.kind in ANCHORED:
        return _anchored(found, position)
    if not found:
        return start, DEFAULT_INDENT
    if position.kind == FIRST:
        index, indent, _ = found[0]
        return index, indent
    index, indent, _ = found[-1]
    return index + 1, indent


def _anchored(found: tuple[tuple[int, str, str], ...],
              position: Position) -> tuple[int, str]:
    """The line above or below the entry the position names.

    An anchor the list does not carry names no position in it, and an
    empty list carries none at all.
    """
    for index, indent, value in found:
        if value == position.anchor:
            offset = 1 if position.kind == AFTER else 0
            return index + offset, indent
    raise TaskError(
        f"the milestone does not list {position.anchor}, so "
        f"'{position.description}' names no position in it; it lists "
        f"{len(found)} task(s)"
    )
