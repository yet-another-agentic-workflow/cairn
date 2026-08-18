"""Questions about one task, and the rule that a task is named by its id.

The group resolves an id to a directory and reports where a path was
written down instead. It also makes the four changes that follow from
those rules rather than from judgement — creating a task with a free id,
moving one into the tier its status implies, placing one in a milestone
and in that milestone's order, and accepting a reviewed one — each of
which states its preconditions and refuses rather than guesses.
"""

from .errors import TaskError
from .paths import Reference, path_references, task_directory

__all__ = [
    "Reference",
    "TaskError",
    "path_references",
    "task_directory",
]
