"""What the harness refuses before it runs.

Two rules, each a failure that recurred and cost more than a retry.

The Flutter toolchain is pinned per package — ``frontend/`` and
``mobile/`` unless the project says otherwise, in any worktree of the
repository — and a call that ignores the pin fails in a way that costs a
retry every time. ``pkill -f`` and ``pgrep -f`` match full command
lines, and the shell running a call holds the call in its own: a
pattern that matches it kills the session's shell. This group makes
both fail before they run, with the right command in the message where
one can be shown to pass.

It reads no records: unlike every other group, its only input is the
payload on its stdin, the repository root, the one configuration key
that says which directories are pinned, the two directories the
harness's shell wrapper names, and — only for a toolchain call it would
refuse — git's list of the repository's worktrees.
"""

from .command import Checkout, Segment, Violation, Word, inspect, segments
from .payload import Request, deny, read_request
from .process_pattern import SelfMatch, Verdict, self_matching
from .shell import Shell

__all__ = [
    "Checkout",
    "Request",
    "Segment",
    "SelfMatch",
    "Shell",
    "Verdict",
    "Violation",
    "Word",
    "deny",
    "inspect",
    "read_request",
    "segments",
    "self_matching",
]
