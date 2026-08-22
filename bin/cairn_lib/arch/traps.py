"""Find the traps in the documentation. Nothing here writes.

A trap is a heading, a fenced ``yaml`` block carrying ``binds:``, and the
prose below it — the format is
``doc/architecture/traps/schema.yml``. This module is the reader: it
walks every markdown file the working tree holds and the format does
not exclude, and hands back one :class:`Trap` per block it finds.

Two things make the walk more than a regular expression.

**Fences nest by length.** A three-backtick block inside a four-backtick
fence is content of the outer fence, not a block of its own. Without
that rule every page explaining the format would register a trap nobody
wrote — including the reference page for the command that reads them.

**A block outside the scanned roots is still read.** The format's own
rule is that such a block is a finding rather than a silent miss, and
something has to see it to report it. Only the two exclusions are
carved out of the question entirely.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Sequence

from ..documents import MalformedDocument, parse
from .model import Trap, TrapFormat

# What marks a block as a trap. The schema describes the shape in prose
# (`block`); the two tokens live here, the way the slice loader keeps
# the name of the file a slice directory holds.
TRAP_KEY = "trap"
TRAP_INFO = "yaml"

# The only files a trap is looked for in.
MARKDOWN_SUFFIX = ".md"

# A fence line: up to three spaces of indent, then a run of at least
# three backticks or tildes, then the info string naming the language.
_FENCE = re.compile(r"^ {0,3}(?P<marker>`{3,}|~{3,})(?P<info>.*)$")

# An ATX heading, with the optional closing run of hashes dropped.
_HEADING = re.compile(r"^ {0,3}#{1,6}\s+(?P<title>.+?)\s*#*\s*$")

# What a markdown renderer drops from a heading before slugging it.
# Underscores stay: `content_json` is an identifier far more often than
# it is emphasis.
_DECORATION = re.compile(r"[`*]")
_UNSLUGGABLE = re.compile(r"[^\w\s-]")
_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class _Fence:
    """One opening fence: what closes it, and what it is."""

    marker: str
    info: str

    def closed_by(self, line: str) -> bool:
        """Does this line close the fence?

        A closing fence is the same character, at least as long, and
        carries no info string of its own.
        """
        found = _FENCE.match(line)
        if found is None or found.group("info").strip():
            return False
        closing = found.group("marker")
        return (closing[0] == self.marker[0]
                and len(closing) >= len(self.marker))

    @property
    def is_trap_fence(self) -> bool:
        """Is this the fence a trap block is written in?"""
        return self.info.strip().split(" ")[0].lower() == TRAP_INFO


def load_traps(root: Path, present: Sequence[str],
               trap_format: TrapFormat) -> tuple[Trap, ...]:
    """Every ``trap:`` block the repository holds, in file order.

    Args:
        root: the repository root, the paths hang off it.
        present: every path the working tree holds, repo-relative.
            Empty means no traps, the same way the joins in
            ``check`` say nothing without it.
        trap_format: the vocabulary from the schema; its exclusions are
            what this does not read at all.

    Returns:
        One :class:`Trap` per block, including the blocks that could not
        be read and the ones sitting outside the declared roots. Judging
        either is ``check``'s, not this module's.
    """
    found: list[Trap] = []
    for path in present:
        if not path.endswith(MARKDOWN_SUFFIX) or trap_format.excludes(path):
            continue
        found.extend(_read(root, path))
    return tuple(found)


def _read(root: Path, path: str) -> tuple[Trap, ...]:
    """One document's blocks; nothing, when it holds no marker.

    A path that was listed and is no longer there — a checkout or a
    rebase landing between the listing and the read — is skipped
    rather than raised on, which is the same tolerance the class
    resolver in ``checking.py`` already has.
    """
    try:
        text = (root / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ()
    if f"{TRAP_KEY}:" not in text:
        return ()
    return tuple(_traps_in(path, text.splitlines()))


def _traps_in(path: str, lines: list[str]) -> Iterator[Trap]:
    """Walk one document, keeping the last heading and the fence depth."""
    title = ""
    index = 0
    while index < len(lines):
        fence = _opening(lines[index])
        if fence is None:
            heading = _HEADING.match(lines[index])
            if heading is not None:
                title = heading.group("title").strip()
            index += 1
            continue
        end = _closing(lines, index + 1, fence)
        if fence.is_trap_fence:
            block = "\n".join(lines[index + 1:end])
            found = _trap(path, index + 1, title, block,
                          _body(lines, end + 1))
            if found is not None:
                yield found
        index = end + 1


def _opening(line: str) -> _Fence | None:
    found = _FENCE.match(line)
    if found is None:
        return None
    return _Fence(marker=found.group("marker"), info=found.group("info"))


def _closing(lines: list[str], start: int, fence: _Fence) -> int:
    """The index of the line closing this fence, or the end of the file.

    An unclosed fence swallows the rest of the document, which is what a
    renderer does with it too.
    """
    for index in range(start, len(lines)):
        if fence.closed_by(lines[index]):
            return index
    return len(lines)


def _body(lines: list[str], start: int) -> str:
    """Everything after the block until the next heading.

    Fences are tracked here as well, so a heading-shaped line inside a
    code sample below the block does not end the trap early.
    """
    collected: list[str] = []
    index = start
    while index < len(lines):
        fence = _opening(lines[index])
        if fence is None:
            if _HEADING.match(lines[index]) is not None:
                break
            collected.append(lines[index])
            index += 1
            continue
        end = _closing(lines, index + 1, fence)
        collected.extend(lines[index:end + 1])
        index = end + 1
    return "\n".join(collected).strip()


def _trap(path: str, line: int, title: str, block: str,
          body: str) -> Trap | None:
    """One fenced ``yaml`` block, if it is a trap at all.

    A ``yaml`` block that carries no ``trap:`` key is an example rather
    than a record, and is not a finding: documents are full of them.
    """
    try:
        parsed = parse(block)
    except MalformedDocument as error:
        if f"{TRAP_KEY}:" not in block:
            return None
        return _unreadable(path, line, title,
                           f"will not parse: {_one_line(error)}")
    if not isinstance(parsed, dict) or TRAP_KEY not in parsed:
        return None
    if len(parsed) > 1:
        beside = ", ".join(sorted(name for name in parsed
                                  if name != TRAP_KEY))
        return _unreadable(path, line, title,
                           f"carries {beside} beside trap:; the block is "
                           f"the trap and nothing else")
    fields = parsed[TRAP_KEY]
    if not isinstance(fields, dict):
        return _unreadable(path, line, title,
                           "trap: carries no fields; it is a mapping "
                           "holding binds:")
    return Trap(path=path, line=line, title=title, anchor=_anchor(title),
                binds=_globs(fields.get("binds")), body=body,
                fields=fields)


def _unreadable(path: str, line: int, title: str, reason: str) -> Trap:
    return Trap(path=path, line=line, title=title, anchor=_anchor(title),
                reason=reason)


def _one_line(error: Exception) -> str:
    """A YAML error as one line, so a finding stays one line."""
    return " ".join(str(error).split())


def _globs(value) -> tuple[str, ...]:
    """A YAML list of globs, tolerating a null or a bare string."""
    if isinstance(value, str):
        return (value.strip(),) if value.strip() else ()
    if not isinstance(value, list):
        return ()
    return tuple(str(entry).strip() for entry in value
                 if str(entry).strip())


def _anchor(title: str) -> str:
    """The heading's own anchor, as a markdown renderer builds one."""
    text = _DECORATION.sub("", title).strip().lower()
    return _WHITESPACE.sub("-", _UNSLUGGABLE.sub("", text))
