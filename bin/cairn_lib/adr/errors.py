"""The error the adr group raises.

A module of its own rather than the module that raises it, as the task
group does: the loader, the claim query and the CLI all raise this one,
and none of them owns the other two.
"""

from __future__ import annotations

from ..errors import CairnError


class AdrError(CairnError):
    """A question about the records could not be answered. The message
    is for the user."""
