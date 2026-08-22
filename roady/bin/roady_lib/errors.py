"""The error every group raises under.

The top level catches this one class, so a group can report a failure the
user should read without the entry point having to know which group ran.
A group's own error type derives from it and keeps its own name and
wording — ``RoadmapError`` still says what it always said.

``ConfigurationError`` is the exception to "one error type per group",
and it is here for the same reason: it is raised before any group is
chosen, while the entry point is still working out which repository the
command is about. It lives beside the base rather than in
:mod:`configuration` because :mod:`link`, which that module is built on,
raises it too — and a module below cannot import from one above.
:mod:`configuration` re-exports it, which is where a reader looks first.
"""

from __future__ import annotations


class RoadyError(Exception):
    """A command could not do its work. The message is for the user."""


class ConfigurationError(RoadyError):
    """The configuration could not be read. The message is for the user."""
