"""What the harness refuses before it runs.

The Flutter toolchain is pinned per package — ``frontend/`` and
``mobile/`` unless the project says otherwise — and a call that ignores
the pin fails in a way that costs a retry every time. This group makes
it fail before it runs, with the right command in the message.

It reads no records: unlike every other group, its only input is the
payload on its stdin, the repository root, and the one configuration key
that says which directories are pinned.
"""

from .command import Segment, Violation, Word, inspect, segments
from .payload import Request, deny, read_request

__all__ = [
    "Request",
    "Segment",
    "Violation",
    "Word",
    "deny",
    "inspect",
    "read_request",
    "segments",
]
