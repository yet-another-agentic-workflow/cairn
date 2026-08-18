"""The error the task group raises.

It gets a module of its own rather than sitting in the module that
raises it, as ``RoadmapError`` does: two modules here raise this one,
and neither is the other's owner.
"""

from __future__ import annotations

from ..errors import RoadyError


class TaskError(RoadyError):
    """A task question could not be answered. The message is for the
    user."""
