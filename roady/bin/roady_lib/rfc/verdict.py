"""A verdict in a human's name, written into the human's row.

Nothing can prove a person wrote a line of a file, and the maintainer
wants an agent to phrase a verdict for them. What this guards against
is a verdict claimed for the maintainer, not a forged one: the lead
reads the row back to the maintainer and writes it after their yes,
the row says who wrote it (``recorded_by``), the commit's subject says
the verdict was recorded in a human's name and by whom, and ``rfc
signed`` lists everything so recorded.

It writes a ``kind: human`` row only, and ``rfc review`` an agent's
only, so neither command can be used for the other's row. A human's
row may hold a verdict already: a maintainer who asked questions
answers again once the RFC is proposed again, and git keeps the
earlier words.

Which row, and why none can be, is decided here; the write, and the
rules every verdict meets, are ``rows.py``'s.
"""

from __future__ import annotations

from datetime import date

from ..task.refusal import Refusal
from .checking import HUMAN
from .model import Rfc
from .rows import Verdict, rows_of


def plan(rfc: Rfc, perspective: str, verdict: str, comment: str,
         recorded_by: str, day: date) -> Verdict:
    """The verdict, and the one row it would fill. Nothing is written."""
    found = rows_of(rfc, perspective, HUMAN)
    row = found[0] if len(found) == 1 else None
    return Verdict(rfc.id, rfc.title, rfc.path, perspective, HUMAN,
                   verdict, comment.strip(), day, row,
                   recorded_by.strip())


def row_refusal(rfc: Rfc, verdict: Verdict) -> Refusal | None:
    """Who recorded it, then the one human row of that perspective."""
    if not verdict.recorded_by:
        return Refusal("a verdict in a human's name says who recorded it",
                       ("--recorded-by maintainer, or lead",))
    found = rows_of(rfc, verdict.perspective, HUMAN)
    if len(found) == 1:
        return None
    if len(found) > 1:
        return Refusal(f"{rfc.id} has {len(found)} human rows for "
                       f"{verdict.perspective}; the lead keeps one")
    return _no_human_row(rfc, verdict.perspective)


def message(verdict: Verdict) -> str:
    """The store commit's message: in whose name, and by whom."""
    return (f"chore(roadmap): record {verdict.perspective} verdict on "
            f"{verdict.rfc_id} in a human's name, by "
            f"{verdict.recorded_by}\n\n{verdict.title}\n")


def _no_human_row(rfc: Rfc, perspective: str) -> Refusal:
    same = [reviewer for reviewer in rfc.reviewers
            if reviewer.perspective == perspective]
    if same:
        return Refusal(
            f"{rfc.id}'s {perspective} row is an {same[0].kind}'s; "
            f"rfc verdict writes a human's row only")
    humans = sorted({reviewer.perspective for reviewer in rfc.reviewers
                     if reviewer.kind == HUMAN})
    return Refusal(f"{rfc.id} has no {perspective} row",
                   (f"its human rows: {', '.join(humans) or 'none'}",))
