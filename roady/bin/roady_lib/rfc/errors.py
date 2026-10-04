"""The error the rfc group raises.

A module of its own, as ``task/errors.py`` is: the schema reader, the
loader and the command line all raise it, and none of them owns the
others.
"""

from __future__ import annotations

from ..errors import RoadyError


class RfcError(RoadyError):
    """An RFC question could not be answered. The message is for the
    user."""
