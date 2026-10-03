"""The error the context group raises.

A module of its own, as the other groups have: "this path is outside the
checkout", "it is in another worktree" and "it names two files" are
mistakes in the question, not a record that would not read, and the
entry point prints either kind under its own name.
"""

from __future__ import annotations

from ..errors import CairnError


class ContextError(CairnError):
    """The question could not be asked. The message is for the user."""
