"""What the harness refuses before it runs.

Two rules, each a failure that recurred and cost more than a retry.

The Flutter toolchain is pinned per package — ``frontend/`` and
``mobile/`` unless the project says otherwise, in any worktree of the
repository — and a call that ignores the pin fails in a way that costs a
retry every time. ``pkill -f`` and ``pgrep -f`` match full command
lines, and a pattern the call's own text holds matches the shell running
it: pkill kills the session's shell. This group makes both fail before
they run, with the right command in the message.

It reads no records: unlike every other group, its only input is the
payload on its stdin, the repository root, the one configuration key
that says which directories are pinned, and — only for an ``fvm`` call
it would refuse — git's list of the repository's worktrees.
"""

from .command import Checkout, Segment, Violation, Word, inspect, segments
from .payload import Request, deny, read_request
from .process_pattern import SelfMatch, self_matching

__all__ = [
    "Checkout",
    "Request",
    "Segment",
    "SelfMatch",
    "Violation",
    "Word",
    "deny",
    "inspect",
    "read_request",
    "segments",
    "self_matching",
]
