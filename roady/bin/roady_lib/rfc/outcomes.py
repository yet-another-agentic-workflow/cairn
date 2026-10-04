"""Did a review change the outcome? The count the retro decides by.

Agent reviews stay only if they change outcomes, and that is a count,
not an opinion. It is a function of the headers as they are now:

```text
reviewed   an agent row whose verdict is no longer pending
changed    a reviewed RFC with an agent row at reject, or an answer
           whose chosen option is not the recommendation
```

An RFC no agent reviewed cannot show what a review did, so it is left
out of both numbers. A human's ``reject`` alone changes nothing here:
the count is about the agents' reviews.

It is a lower bound. A recommendation the lead changed after an
agent's ``questions`` reads as the recommendation the answer agreed
with; the header keeps no history.

Nothing here reads or prints.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from ..roadmap.model import natural_key
from .checking import AGENT
from .model import Rfc
from .waiting import PENDING

REJECT = "reject"


@dataclass(frozen=True)
class Outcome:
    """One reviewed RFC, and what made it changed if it was."""

    rfc_id: str
    title: str
    reasons: tuple[str, ...]

    @property
    def changed(self) -> bool:
        return bool(self.reasons)


def outcomes(rfcs: Sequence[Rfc]) -> tuple[Outcome, ...]:
    """One outcome per reviewed RFC, in id order.

    Args:
        rfcs: every RFC that could be read, in any state.
    """
    found = [Outcome(rfc.id, rfc.title, reasons(rfc))
             for rfc in rfcs if is_reviewed(rfc)]
    return tuple(sorted(found, key=lambda outcome:
                        natural_key(outcome.rfc_id)))


def is_reviewed(rfc: Rfc) -> bool:
    return any(reviewer.kind == AGENT and reviewer.verdict != PENDING
               for reviewer in rfc.reviewers)


def reasons(rfc: Rfc) -> tuple[str, ...]:
    """What makes this RFC changed: none, one or both."""
    found = []
    rejecting = [reviewer.perspective for reviewer in rfc.reviewers
                 if reviewer.kind == AGENT and reviewer.verdict == REJECT]
    if rejecting:
        found.append(f"agent reject: {', '.join(rejecting)}")
    answer = rfc.answer
    if (answer is not None and answer.chosen and rfc.recommendation
            and answer.chosen != rfc.recommendation):
        found.append(f"answer {answer.chosen}, recommended "
                     f"{rfc.recommendation}")
    return tuple(found)
