"""The error every group raises under.

The top level catches this one class, so a group can report a failure the
user should read without the entry point having to know which group ran.
A group's own error type derives from it and keeps its own name and
wording — ``RoadmapError`` still says what it always said.
"""

from __future__ import annotations


class CairnError(Exception):
    """A command could not do its work. The message is for the user."""
