"""The error the arch group raises.

A module of its own, as the adr and task groups have: the loader raises
it and the CLI reports it, and neither owns the other.
"""

from __future__ import annotations

from ..errors import CairnError


class ArchError(CairnError):
    """A question about the registries could not be answered. The message
    is for the user."""
