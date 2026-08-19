"""The error the friction group raises.

A module of its own, as the adr and arch groups have: a group raising
another group's error reports the wrong kind of problem, and "the
records are broken" is not what a missing inbox means.
"""

from __future__ import annotations

from ..errors import CairnError


class FrictionError(CairnError):
    """The inbox could not be read. The message is for the user."""
