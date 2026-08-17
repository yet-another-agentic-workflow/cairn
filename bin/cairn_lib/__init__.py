"""cairn: one entry point over the records this project keeps.

One package per subcommand group, each owning its own parser, model and
loader. ``main`` is the entry point ``bin/cairn`` calls.
"""

from .cli import main
from .errors import CairnError
from .exits import EXIT_ERROR, EXIT_OK

__all__ = [
    "CairnError",
    "EXIT_ERROR",
    "EXIT_OK",
    "main",
]
