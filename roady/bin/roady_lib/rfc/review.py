"""An agent's verdict on an RFC, written into its pending row.

The lead names the perspectives an RFC is reviewed from by adding a
reviewer row for each — ``kind: agent``, ``verdict: pending`` — and the
reviewing agent fills those rows through ``rfc review``. It never adds
one, and it never writes a human's row: a verdict in a human's name is
not an agent's to give, and this command is where that is enforced,
rather than a sentence in the skill.

It fills a pending row only. A row that already holds a verdict is
refused, so an earlier ``reject`` stays in the header — the header is
what ``rfc outcomes`` counts — and a second review of one perspective
needs a second pending row from the lead.

``plan`` and ``refusals`` decide and touch nothing; ``perform`` is the
one writer. The verdict needs more than a line edit, so the
``reviewers:`` block is re-emitted whole and the lines around it are
left as they were; the file is then read back, and a header whose
values differ from the planned one in anything but that row is never
written.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from ..configuration import Identity
from ..documents import Block, MalformedDocument, emit, parse
from ..task.refusal import Refusal
from ..task.transition import titled_message
from .checking import AGENT
from .errors import RfcError
from .flow import errors_as
from .loading import reviewer_of
from .model import Records, Rfc, Vocabulary
from .schema import META_FILE, RfcSchema
from .waiting import PENDING
from .writing import commit_rfc

# The states a review may be written in.
REVIEWABLE = ("draft", "proposed")

REVIEWERS_FIELD = "reviewers"
_VERDICT_FIELD = "verdict"

# The block's first line: the key at column zero, then a value or none.
_BLOCK_KEY = re.compile(rf"^{REVIEWERS_FIELD}:(\s|$)")


@dataclass(frozen=True)
class Review:
    """One verdict for one perspective. ``directory`` is store-relative;
    ``row`` the position of the row it fills, or None when none can be.
    """

    rfc_id: str
    title: str
    directory: str
    perspective: str
    verdict: str
    comment: str
    day: date
    row: int | None


def plan(rfc: Rfc, perspective: str, verdict: str, comment: str,
         day: date) -> Review:
    """The review, and the one row it would fill. Nothing is written."""
    pending = _pending_rows(rfc, perspective)
    row = pending[0] if len(pending) == 1 else None
    return Review(rfc.id, rfc.title, rfc.path, perspective, verdict,
                  comment.strip(), day, row)


def refusals(records: Records, rfc: Rfc, review: Review,
             schema: RfcSchema, vocabulary: Vocabulary,
             board: frozenset[str]) -> tuple[Refusal, ...]:
    """Why this verdict cannot be written, or nothing when it can.

    The arguments first, then the RFC's state, then the row, then the
    RFC as it would read after the write.
    """
    refused = (_verdict_refusal(review, schema)
               or _comment_refusal(review)
               or _state_refusal(rfc)
               or _row_refusal(rfc, review))
    if refused is not None:
        return (refused,)
    errors = errors_as(records, reviewed(rfc, review), schema,
                       vocabulary, board)
    if not errors:
        return ()
    return (Refusal(
        f"{rfc.id} would have {_counted(len(errors))} after this "
        f"review; nothing is written",
        tuple(finding.message for finding in errors)),)


def reviewed(rfc: Rfc, review: Review) -> Rfc:
    """The RFC as it would read after the write."""
    rows = filled_rows(rfc.header, review)
    return replace(rfc, reviewers=tuple(map(reviewer_of, rows)),
                   header={**rfc.header, REVIEWERS_FIELD: rows})


def filled_rows(header: dict, review: Review) -> list:
    """The header's reviewer rows, the reviewed one filled.

    A filled row keeps its keys in their order; ``date`` and
    ``comment`` are added after them when it had neither.
    """
    rows = list(header[REVIEWERS_FIELD])
    rows[review.row] = {**rows[review.row],
                        _VERDICT_FIELD: review.verdict,
                        "date": review.day,
                        "comment": Block(f"{review.comment}\n")}
    return rows


def perform(store: Path, review: Review, identity: Identity) -> str | None:
    """Write the row, and commit the RFC's directory.

    Returns:
        The commit's hash, or None when there was nothing to commit.

    Raises:
        RfcError: the header cannot be rewritten without touching
            something outside the row; nothing is written.
        RoadyError: git refused the commit; the edit stays on disk.
    """
    meta = store / review.directory / META_FILE
    text = meta.read_text(encoding="utf-8")
    header = parse(text)
    rows = filled_rows(header, review)
    rewritten = with_reviewers(text, rows)
    _prove(rewritten, {**header, REVIEWERS_FIELD: rows}, meta)
    meta.write_text(rewritten, encoding="utf-8")
    return commit_rfc(store, review.directory, _message(review),
                      identity)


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


def _pending_rows(rfc: Rfc, perspective: str) -> list[int]:
    return [index for index, reviewer in enumerate(rfc.reviewers)
            if reviewer.perspective == perspective
            and reviewer.kind == AGENT and reviewer.verdict == PENDING]


def _verdict_refusal(review: Review, schema: RfcSchema) -> Refusal | None:
    allowed = tuple(verdict for verdict in _verdicts(schema)
                    if verdict != PENDING)
    if review.verdict in allowed:
        return None
    return Refusal(f"'{review.verdict}' is not a verdict a review gives",
                   (f"a review gives {', '.join(allowed)}",))


def _verdicts(schema: RfcSchema) -> tuple[str, ...]:
    structure = schema.structures.get("reviewer")
    field = structure.field(_VERDICT_FIELD) if structure else None
    if field is None:
        raise RfcError("schema.yml declares no rfc -> reviewer -> "
                       "required_fields -> verdict")
    return field.allowed


def _comment_refusal(review: Review) -> Refusal | None:
    if review.comment:
        return None
    return Refusal("a review needs a comment",
                   ("name the answer that decided the verdict",))


def _state_refusal(rfc: Rfc) -> Refusal | None:
    if rfc.state in REVIEWABLE:
        return None
    return Refusal(f"{rfc.id} is {rfc.state or 'in no state'}; only a "
                   f"draft or a proposed RFC is reviewed")


def _row_refusal(rfc: Rfc, review: Review) -> Refusal | None:
    """The one pending agent row of that perspective, or why not."""
    raw = rfc.header.get(REVIEWERS_FIELD)
    if not isinstance(raw, list) or len(raw) != len(rfc.reviewers):
        return Refusal(f"{rfc.id}'s {REVIEWERS_FIELD} is not a list of "
                       f"rows", ("roady rfc check names it",))
    pending = _pending_rows(rfc, review.perspective)
    if len(pending) == 1:
        return None
    if len(pending) > 1:
        return Refusal(f"{rfc.id} has {len(pending)} pending agent rows "
                       f"for {review.perspective}; the lead keeps one")
    return _no_pending_row(rfc, review.perspective)


def _no_pending_row(rfc: Rfc, perspective: str) -> Refusal:
    same = [reviewer for reviewer in rfc.reviewers
            if reviewer.perspective == perspective]
    agents = [reviewer for reviewer in same if reviewer.kind == AGENT]
    if agents:
        said = ", ".join(reviewer.verdict for reviewer in agents)
        return Refusal(
            f"{rfc.id}'s {perspective} (agent) row already says {said}",
            ("a second review needs a new pending row from the lead",))
    if same:
        return Refusal(
            f"{rfc.id}'s {perspective} row is a {same[0].kind}'s; "
            f"rfc review writes an agent's row only")
    open_rows = sorted({reviewer.perspective
                        for reviewer in rfc.reviewers
                        if reviewer.kind == AGENT
                        and reviewer.verdict == PENDING})
    return Refusal(
        f"{rfc.id} has no {perspective} row",
        (f"its pending agent rows: {', '.join(open_rows) or 'none'}",))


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
                       f"reviewed row; nothing is written")


def _message(review: Review) -> str:
    return titled_message(f"{review.perspective} review of",
                          review.rfc_id, review.title)


def _counted(count: int) -> str:
    return f"{count} error" if count == 1 else f"{count} errors"
