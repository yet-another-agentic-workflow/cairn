"""Everything recorded in a human's name, newest first.

``human`` in a reviewer row is a trace, not a lock: an agent may write
a maintainer's verdict once the maintainer said yes to the row read
back to them. This is the list that keeps that honest — every verdict
in a human row, the current one and every earlier one its history
keeps, across every RFC, with who recorded it — so the maintainer can
read in one place what stands in their name. Every verdict ever
recorded stays: a re-answer keeps the earlier one.

The option shown is the one the human's own accept named, never one
taken from the answer: an answer is the lead's, and could choose an
option the human did not.

Nothing here reads or prints.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from ..roadmap.model import natural_key
from .checking import HUMAN, PENDING
from .model import Earlier, Reviewer, Rfc


@dataclass(frozen=True)
class Signed:
    """One verdict in a human's name. ``earlier`` when a later verdict
    on the same row replaced it."""

    date: str
    rfc_id: str
    title: str
    perspective: str
    verdict: str
    option: str
    recorded_by: str
    earlier: bool = False


def signed(rfcs: Sequence[Rfc]) -> tuple[Signed, ...]:
    """Every human verdict, current and earlier, newest first.

    On one date the current verdict comes before the earlier ones, and
    RFCs come in id order. A verdict with no date sorts last: it cannot
    say when it was given.
    """
    found = [entry for rfc in sorted(rfcs, key=lambda rfc:
                                     natural_key(rfc.id))
             for reviewer in rfc.reviewers if reviewer.kind == HUMAN
             for entry in _entries(rfc, reviewer)]
    return tuple(sorted(found, key=lambda entry: entry.date,
                        reverse=True))


def _entries(rfc: Rfc, reviewer: Reviewer) -> list[Signed]:
    """The row's current verdict, then its earlier ones, newest first."""
    entries = []
    if reviewer.verdict and reviewer.verdict != PENDING:
        entries.append(_signed(rfc, reviewer.perspective, reviewer,
                               earlier=False))
    entries.extend(_signed(rfc, reviewer.perspective, earlier,
                           earlier=True)
                   for earlier in reversed(reviewer.history))
    return entries


def _signed(rfc: Rfc, perspective: str, said: Reviewer | Earlier,
            earlier: bool) -> Signed:
    return Signed(said.date, rfc.id, rfc.title, perspective, said.verdict,
                  said.option, said.recorded_by, earlier)
