"""An agent's verdict on an RFC, written into its pending row.

The lead names the perspectives an RFC is reviewed from by adding a
reviewer row for each — ``kind: agent``, ``verdict: pending`` — and the
reviewing agent fills those rows through ``rfc review``. It never adds
one, and it never writes a human's row: a verdict in a human's name is
not an agent's to give, and this command is where that is enforced,
rather than a sentence in the skill. ``rfc verdict`` is the human's
(``verdict.py``).

It fills a pending row only. A row that already holds a verdict is
refused, so an earlier ``reject`` stays in the header — the header is
what ``rfc outcomes`` counts — and a second review of one perspective
needs a second pending row from the lead.

Which row, and why none can be, is decided here; the write, and the
rules every verdict meets, are ``rows.py``'s.
"""

from __future__ import annotations

from datetime import date

from ..task.refusal import Refusal
from ..task.transition import titled_message
from .checking import AGENT, PENDING
from .model import Rfc
from .rows import Verdict, rows_of


def plan(rfc: Rfc, perspective: str, verdict: str, comment: str,
         day: date, option: str = "") -> Verdict:
    """The review, and the one row it would fill. Nothing is written.

    ``option`` is optional for an agent: the option its accept accepts.
    """
    pending = _pending_rows(rfc, perspective)
    row = pending[0] if len(pending) == 1 else None
    return Verdict(rfc.id, rfc.title, rfc.path, perspective, AGENT,
                   verdict, comment.strip(), day, row,
                   option=option.strip())


def row_refusal(rfc: Rfc, perspective: str) -> Refusal | None:
    """The one pending agent row of that perspective, or why not."""
    pending = _pending_rows(rfc, perspective)
    if len(pending) == 1:
        return None
    if len(pending) > 1:
        return Refusal(f"{rfc.id} has {len(pending)} pending agent rows "
                       f"for {perspective}; the lead keeps one")
    return _no_pending_row(rfc, perspective)


def message(review: Verdict) -> str:
    """The store commit's message: whose review, of which RFC."""
    return titled_message(f"{review.perspective} review of",
                          review.rfc_id, review.title)


def _pending_rows(rfc: Rfc, perspective: str) -> list[int]:
    return [index for index in rows_of(rfc, perspective, AGENT)
            if rfc.reviewers[index].verdict == PENDING]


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
