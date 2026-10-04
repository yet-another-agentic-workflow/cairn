"""Which RFCs wait for a human: the maintainer's list, computed.

A lead used to count this by hand and report it, and got it wrong. It
is a function of the headers: proposed, with a human reviewer whose
verdict is still pending. A human who answered ``questions`` has
answered; the RFC is back with the lead until it is proposed again.

Nothing here reads or prints.
"""

from __future__ import annotations

from typing import Sequence

from ..roadmap.model import natural_key
from .checking import HUMAN
from .model import Rfc

# The values whose meaning is this list.
PROPOSED = "proposed"
PENDING = "pending"


def waiting(rfcs: Sequence[Rfc]) -> tuple[Rfc, ...]:
    """The proposed RFCs a human reviewer has not answered, in id order.

    Args:
        rfcs: every RFC that could be read.
    """
    found = [rfc for rfc in rfcs if waits_for_a_human(rfc)]
    return tuple(sorted(found, key=lambda rfc: natural_key(rfc.id)))


def waits_for_a_human(rfc: Rfc) -> bool:
    return rfc.state == PROPOSED and any(
        reviewer.kind == HUMAN and reviewer.verdict == PENDING
        for reviewer in rfc.reviewers)
