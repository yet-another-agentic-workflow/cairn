"""Writing one verdict into one reviewer row, and committing it.

Two commands write a verdict: ``rfc review``, an agent's, and ``rfc
verdict``, one in a human's name. Which row each may fill is theirs
(``review.py``, ``verdict.py``); what they share is here — the rules
every verdict meets, the RFC as it would read after the write, and the
write itself.

A verdict needs more than a line edit, so the ``reviewers:`` block is
re-emitted whole and the lines around it are left as they were. The
file is then read back, and a header whose values differ from the
planned one anywhere but the filled row is never written.

Nothing a row held is dropped: a verdict already in the row moves into
its ``history`` before the new one is written. Only ``rfc verdict``
reaches that case; ``rfc review`` fills pending rows alone.

``refusals`` and ``reviewed`` decide and touch nothing; ``perform`` is
the one writer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from ..configuration import Identity
from ..documents import Block, MalformedDocument, emit, parse
from ..task.refusal import Refusal
from .checking import (
    ACCEPT,
    HISTORY,
    OPTION,
    PENDING,
    RECORDED_BY,
    REVIEWER_STRUCTURE,
)
from .errors import RfcError
from .flow import errors_as
from .loading import reviewer_of
from .model import Records, Rfc, Vocabulary
from .schema import META_FILE, RfcSchema
from .writing import commit_rfc

# The states a verdict may be written in: an answered or closed
# question is not reviewed.
REVIEWABLE = ("draft", "proposed")

REVIEWERS_FIELD = "reviewers"
_VERDICT_FIELD = "verdict"

# What one verdict is, and what moves into the history when the row is
# answered again.
_VERDICT_KEYS = (_VERDICT_FIELD, OPTION, "date", "comment", RECORDED_BY)

# The block's first line: the key at column zero, then a value or none.
_BLOCK_KEY = re.compile(rf"^{REVIEWERS_FIELD}:(\s|$)")


@dataclass(frozen=True)
class Verdict:
    """One verdict for one row. ``directory`` is store-relative; ``row``
    the position of the row it fills, or None when none can be.
    ``recorded_by`` and ``option`` are written only when not empty.
    """

    rfc_id: str
    title: str
    directory: str
    perspective: str
    kind: str
    verdict: str
    comment: str
    day: date
    row: int | None
    recorded_by: str = ""
    option: str = ""


def refusals(records: Records, rfc: Rfc, verdict: Verdict,
             row_refusal: Refusal | None, schema: RfcSchema,
             vocabulary: Vocabulary,
             board: frozenset[str]) -> tuple[Refusal, ...]:
    """Why this verdict cannot be written, or nothing when it can.

    The arguments first, then the RFC's state, then the row — the
    caller's answer — then the RFC as it would read after the write.
    """
    refused = (_verdict_refusal(verdict, schema)
               or _comment_refusal(verdict)
               or _option_refusal(rfc, verdict)
               or _state_refusal(rfc)
               or _shape_refusal(rfc)
               or row_refusal)
    if refused is not None:
        return (refused,)
    errors = errors_as(records, reviewed(rfc, verdict), schema,
                       vocabulary, board)
    if not errors:
        return ()
    return (Refusal(
        f"{rfc.id} would have {_counted(len(errors))} after this "
        f"verdict; nothing is written",
        tuple(finding.message for finding in errors)),)


def rows_of(rfc: Rfc, perspective: str, kind: str) -> list[int]:
    """The positions of this perspective's rows of this kind."""
    return [index for index, reviewer in enumerate(rfc.reviewers)
            if reviewer.perspective == perspective
            and reviewer.kind == kind]


def reviewed(rfc: Rfc, verdict: Verdict) -> Rfc:
    """The RFC as it would read after the write."""
    rows = filled_rows(rfc.header, verdict)
    return replace(rfc, reviewers=tuple(map(reviewer_of, rows)),
                   header={**rfc.header, REVIEWERS_FIELD: rows})


def filled_rows(header: dict, verdict: Verdict) -> list:
    """The header's reviewer rows, the one written filled.

    The row keeps every key that is not a verdict's. A verdict it held
    already moves into its ``history``, oldest first: nothing recorded
    in a row is dropped by the next one.
    """
    rows = list(header[REVIEWERS_FIELD])
    row = rows[verdict.row]
    history = list(row.get(HISTORY) or [])
    earlier = {key: row[key] for key in _VERDICT_KEYS
               if row.get(key) is not None}
    if str(earlier.get(_VERDICT_FIELD, PENDING)) != PENDING:
        history.append(earlier)
    filled = {key: value for key, value in row.items()
              if key not in (*_VERDICT_KEYS, HISTORY)}
    filled[_VERDICT_FIELD] = verdict.verdict
    if verdict.option:
        filled[OPTION] = verdict.option
    filled["date"] = verdict.day
    filled["comment"] = Block(f"{verdict.comment}\n")
    if verdict.recorded_by:
        filled[RECORDED_BY] = verdict.recorded_by
    if history:
        filled[HISTORY] = history
    rows[verdict.row] = filled
    return rows


def perform(store: Path, verdict: Verdict, message: str,
            identity: Identity) -> str | None:
    """Write the row, and commit the RFC's directory.

    Returns:
        The commit's hash, or None when there was nothing to commit.

    Raises:
        RfcError: the header cannot be rewritten without touching
            something outside the row; nothing is written.
        RoadyError: git refused the commit; the edit stays on disk.
    """
    meta = store / verdict.directory / META_FILE
    text = meta.read_text(encoding="utf-8")
    header = parse(text)
    rows = filled_rows(header, verdict)
    rewritten = with_reviewers(text, rows)
    _prove(rewritten, {**header, REVIEWERS_FIELD: rows}, meta)
    meta.write_text(rewritten, encoding="utf-8")
    return commit_rfc(store, verdict.directory, message, identity)


def with_reviewers(text: str, rows: list) -> str:
    """The header text with its ``reviewers:`` block replaced.

    Every line before and after the block is kept as it was, comments
    included.

    Raises:
        RfcError: there is not exactly one top-level ``reviewers:``
            line, or the block holds a comment the rewrite would drop.
    """
    lines = text.splitlines(keepends=True)
    start = _block_start(lines)
    end = _block_end(lines, start)
    if any(line.lstrip().startswith("#") for line in lines[start:end]):
        raise RfcError(f"the {REVIEWERS_FIELD} block holds a comment, "
                       f"which a rewrite would drop; move it above the "
                       f"block")
    block = "".join(f"  {line}" if line.strip() else line
                    for line in emit(rows).splitlines(keepends=True))
    return "".join([*lines[:start], f"{REVIEWERS_FIELD}:\n", block,
                    *lines[end:]])


def _verdict_refusal(verdict: Verdict,
                     schema: RfcSchema) -> Refusal | None:
    allowed = tuple(word for word in _verdicts(schema)
                    if word != PENDING)
    if verdict.verdict in allowed:
        return None
    return Refusal(f"'{verdict.verdict}' is not a verdict a review gives",
                   (f"a review gives {', '.join(allowed)}",))


def _verdicts(schema: RfcSchema) -> tuple[str, ...]:
    structure = schema.structures.get(REVIEWER_STRUCTURE)
    field = structure.field(_VERDICT_FIELD) if structure else None
    if field is None:
        raise RfcError("schema.yml declares no rfc -> reviewer -> "
                       "required_fields -> verdict")
    return field.allowed


def _comment_refusal(verdict: Verdict) -> Refusal | None:
    if verdict.comment:
        return None
    return Refusal("a verdict needs a comment",
                   ("name the answer that decided it",))


def _option_refusal(rfc: Rfc, verdict: Verdict) -> Refusal | None:
    """An option is named by an accept only, and is one of the RFC's."""
    if not verdict.option:
        return None
    if verdict.verdict != ACCEPT:
        return Refusal(f"only an accept names an option; "
                       f"{verdict.verdict} names none")
    if verdict.option in rfc.option_keys:
        return None
    return Refusal(f"{rfc.id} has no option '{verdict.option}'",
                   (f"its options: {', '.join(rfc.option_keys) or 'none'}",))


def _state_refusal(rfc: Rfc) -> Refusal | None:
    if rfc.state in REVIEWABLE:
        return None
    return Refusal(f"{rfc.id} is {rfc.state or 'in no state'}; only a "
                   f"draft or a proposed RFC is reviewed")


def _shape_refusal(rfc: Rfc) -> Refusal | None:
    """Every row a mapping, so a typed row's position is the file's."""
    raw = rfc.header.get(REVIEWERS_FIELD)
    if isinstance(raw, list) and len(raw) == len(rfc.reviewers):
        return None
    return Refusal(f"{rfc.id}'s {REVIEWERS_FIELD} is not a list of rows",
                   ("roady rfc check names it",))


def _block_start(lines: list[str]) -> int:
    found = [index for index, line in enumerate(lines)
             if _BLOCK_KEY.match(line)]
    if len(found) != 1:
        raise RfcError(f"the header holds {len(found)} top-level "
                       f"'{REVIEWERS_FIELD}:' lines; it needs one")
    return found[0]


def _block_end(lines: list[str], start: int) -> int:
    """The first line after the block: the next top-level key or
    comment. Blank lines before it stay outside the block."""
    end = start + 1
    while end < len(lines) and _continues(lines[end]):
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return end


def _continues(line: str) -> bool:
    """A line inside a block at column zero: blank, indented, or a list
    item written flush with its key."""
    return (not line.strip() or line[0] in " \t"
            or line.startswith("- ") or line.rstrip() == "-")


def _prove(text: str, planned: dict, meta: Path) -> None:
    """The rewritten header reads back as the planned one, or nothing
    is written."""
    try:
        read = parse(text)
    except MalformedDocument as error:
        raise RfcError(f"{meta}: the rewrite would not parse; nothing "
                       f"is written: {error}") from error
    if read != planned:
        raise RfcError(f"{meta}: the rewrite would change more than the "
                       f"one row; nothing is written")


def _counted(count: int) -> str:
    return f"{count} error" if count == 1 else f"{count} errors"
