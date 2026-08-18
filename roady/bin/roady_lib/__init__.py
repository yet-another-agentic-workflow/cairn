"""roady: one entry point over the work records a project keeps.

One package per subcommand group, each owning its own parser, model and
loader. ``main`` is the entry point ``bin/roady`` calls.
"""

from .cli import main
from .errors import RoadyError
from .exits import EXIT_ERROR, EXIT_OK

__all__ = [
    "EXIT_ERROR",
    "EXIT_OK",
    "RoadyError",
    "main",
]
