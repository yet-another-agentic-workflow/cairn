"""Everything recorded in a human's name, newest first.

``human`` in a reviewer row is a trace, not a lock: an agent may write
a maintainer's verdict once the maintainer said yes to the row read
back to them. This is the list that keeps that honest — every human
row holding a verdict, across every RFC, with who recorded it — so the
maintainer can read in one place what stands in their name.

Nothing here reads or prints.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from ..roadmap.model import natural_key
from .checking import ACCEPT, ACCEPTED, HUMAN, PENDING
from .model import Rfc


@dataclass(frozen=True)
class Signed:
    """One verdict in a human's name. ``chosen`` is the answer's option
    when the human accepted an RFC that is accepted, else empty."""

    date: str
    rfc_id: str
    title: str
    perspective: str
    verdict: str
    chosen: str
    recorded_by: str


def signed(rfcs: Sequence[Rfc]) -> tuple[Signed, ...]:
    """Every human row with a verdict, newest first, then by RFC id.

    A row with no date sorts last: it cannot say when it was given.
    """
    found = [_signed(rfc, reviewer) for rfc in rfcs
             for reviewer in rfc.reviewers
             if reviewer.kind == HUMAN and reviewer.verdict
             and reviewer.verdict != PENDING]
    by_id = sorted(found, key=lambda entry: natural_key(entry.rfc_id))
    return tuple(sorted(by_id, key=lambda entry: entry.date,
                        reverse=True))


def _signed(rfc: Rfc, reviewer) -> Signed:
    chosen = ""
    if (rfc.state == ACCEPTED and reviewer.verdict == ACCEPT
            and rfc.answer is not None):
        chosen = rfc.answer.chosen
    return Signed(reviewer.date, rfc.id, rfc.title, reviewer.perspective,
                  reviewer.verdict, chosen, reviewer.recorded_by)
