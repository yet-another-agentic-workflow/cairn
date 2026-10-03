"""What the inbox holds: reports, a ledger, and what could not be read.

A report is kept as its frontmatter plus the body **verbatim**. Sixteen
of the imported sections were written as ``##`` headings, one as ``#``,
with bullets in two markers and one item as a YAML block — so nothing
here parses an item. The body is text, and reading it is the pass's
work, not the command's (P001).

The ledger carries two memories that are deliberately separate.
``judged`` is where the last pass stopped, in report ids; the items and
their verdicts are per item, and one item spans several reports. Only
``judged`` is modelled here, because that is the only thing a read-only
listing may act on: filtering by somebody's opinion is what would hide
a dismissed item that has recurred.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# A report with no date still has to sort. Loading always finds one —
# the file's own, where the frontmatter is silent — so this is for a
# report built without it. It goes last rather than first: an unknown
# date is not evidence of being old.
UNDATED = "9999-99-99"


@dataclass(frozen=True)
class Report:
    """One activity's friction, as it was written.

    Attributes:
        id: the file's stem, ``<skill>-<origin>``. What the ledger's
            ``judged`` names, so it survives the file being appended to.
        skill: the skill that was running, or ``session``. From the
            frontmatter, else from the name; empty when neither says.
        origin: a task id, or a date where the activity had none. Read
            as ``skill`` is.
        date: when it was written, as the frontmatter spells it, else
            the day the file was last written.
        path: where it is on disk.
        body: everything below the frontmatter, verbatim.
    """

    id: str
    skill: str
    origin: str
    date: str
    path: Path
    body: str

    @property
    def order(self) -> tuple[str, str]:
        """Oldest first, and by id where two share a date."""
        return (self.date or UNDATED, self.id)


@dataclass(frozen=True)
class Ledger:
    """The pass's memory of where it stopped."""

    version: str
    judged: frozenset[str]

    @classmethod
    def empty(cls) -> "Ledger":
        """What an absent or unreadable ledger means: nothing judged."""
        return cls(version="", judged=frozenset())


@dataclass(frozen=True)
class Inbox:
    """One project's store, read.

    Attributes:
        store: the directory itself, as ``cairn friction store`` prints.
        reports: every report on disk, in no particular order.
        ledger: what has been judged.
        warnings: what could not be read, for stderr. A warning never
            removes a report from the answer — a report missing a field
            is still the evidence somebody wrote down.
    """

    store: Path
    reports: tuple[Report, ...]
    ledger: Ledger
    warnings: tuple[str, ...]
