"""Exit codes shared by every group.

Kept apart from the parser so that a group can return one without
importing the top level, which imports the groups.

    0  the command succeeded
    1  the command could not do its work

A group may add codes of its own above these; ``adr check`` uses 2 for
"the graph is broken", which is an answer rather than a failure.
"""

from __future__ import annotations

EXIT_OK = 0
EXIT_ERROR = 1
