"""Which reports the ledger has not judged, and in what order.

The whole computation is a set difference and a sort. It clusters
nothing and it filters by nothing but ``judged``: "the same friction
phrased differently" is semantic, and per P001 that half is the agent's.

Oldest first, because the point of the order is that a recurrence is
read after the thing it recurs from.
"""

from __future__ import annotations

from .model import Inbox, Report


def pending(inbox: Inbox) -> tuple[Report, ...]:
    """The reports no pass has read, oldest first."""
    return ordered(report for report in inbox.reports
                   if report.id not in inbox.ledger.judged)


def judged(inbox: Inbox) -> tuple[Report, ...]:
    """The reports a pass has read, oldest first."""
    return ordered(report for report in inbox.reports
                   if report.id in inbox.ledger.judged)


def ordered(reports) -> tuple[Report, ...]:
    """Oldest first, and by id where two share a date."""
    return tuple(sorted(reports, key=lambda report: report.order))


def forgotten(inbox: Inbox) -> tuple[str, ...]:
    """Ids the ledger judged that no report on disk carries.

    A report is never moved or deleted once written, so this means the
    store lost a file or the id was mistyped. It is a warning and not a
    finding: the listing still answers.
    """
    present = {report.id for report in inbox.reports}
    return tuple(sorted(inbox.ledger.judged - present))
