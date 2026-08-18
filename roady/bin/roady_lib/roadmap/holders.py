"""Who is working on which task, derived from the local branches.

Three worktrees share one ``.git``, and a task being built in one of
them is invisible from another until the work is merged. Nothing needs
to be recorded for that: the branch convention
``<type>/<TaskID>-<slug>`` already carries the id, and git already knows
which worktree has each branch checked out. So the holder is read, never
written — there is no claim to make, and none to go stale.

``read_holders`` is the only function here that touches git;
``holders_by_task`` is a function of a task id sequence and a
``Checkout`` sequence, so every matching rule is tested without a
repository. Failure is one case rather than three: no repository, no
git, and a git too old to say where a branch is checked out all arrive
as a ``RoadyError``, and all become the same warning beside a board that
still prints.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from ..errors import RoadyError
from ..repository import Checkout, branch_checkouts

# Separates the worktree from the branch inside one holder. No space, so
# the column stays countable with `awk`, and no truncation, so the cell
# greps against a real branch name.
HOLDER_SEPARATOR = ":"

# Said once when git cannot be asked at all, so the board prints with an
# empty holder column rather than failing over a derived nicety.
UNAVAILABLE_WARNING = "who holds a task is unavailable: {reason}"


@dataclass(frozen=True)
class Holders:
    """Which holders each task has, and what could not be read.

    A task nobody holds is absent from ``by_task`` rather than mapped to
    an empty tuple: rendering an absence belongs to the listing, beside
    the columns that already render one.
    """

    by_task: Mapping[str, tuple[str, ...]]
    warnings: tuple[str, ...] = ()


def read_holders(root: Path, task_ids: Iterable[str]) -> Holders:
    """Ask git which branches name these tasks, and where they live.

    Args:
        root: a directory inside the working tree to ask about — the
            roadmap's own root, so a roadmap outside a repository
            degrades rather than reporting some other repository's
            branches.
        task_ids: the ids to look for. The roadmap is the authority on
            what an id is; a branch naming no known task is not this
            column's problem.

    Returns:
        The holders per task. When git cannot be asked, no task has a
        holder and the reason is in ``warnings``.
    """
    try:
        checkouts = branch_checkouts(root)
    except RoadyError as error:
        return Holders({}, (UNAVAILABLE_WARNING.format(reason=error),))
    return Holders(holders_by_task(task_ids, checkouts))


def holders_by_task(
    task_ids: Iterable[str], checkouts: Sequence[Checkout],
) -> dict[str, tuple[str, ...]]:
    """Match branches to tasks, and render each match as a holder.

    Every branch counts, whatever the task's status: a finished task
    with a branch still on disk is a branch that was never deleted, and
    that is worth seeing rather than hiding behind the status.

    Args:
        task_ids: the ids to look for.
        checkouts: the branches to search, in any order.

    Returns:
        Each held task's holders, in branch-name order. An id no branch
        names is absent.
    """
    ordered = sorted(checkouts, key=lambda checkout: checkout.branch)
    held = {}
    for task_id in task_ids:
        naming = [checkout for checkout in ordered
                  if _names(checkout.branch, task_id)]
        if naming:
            held[task_id] = tuple(_holder(checkout) for checkout in naming)
    return held


def _names(branch: str, task_id: str) -> bool:
    """Does this branch name that task?

    The id has to stand on its own in the branch name, or ``F062``
    would claim ``feat/F0620-elsewhere``. Case is folded, as the
    roadmap folds it when looking a task up.
    """
    return _boundary_pattern(task_id).search(branch) is not None


def _boundary_pattern(task_id: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?<![0-9A-Za-z]){re.escape(task_id)}(?![0-9A-Za-z])",
        re.IGNORECASE,
    )


def _holder(checkout: Checkout) -> str:
    """One holder: the worktree that holds the branch, or the branch.

    The worktree is its directory's basename, verbatim. A shared prefix
    across the checkouts is a fact about one machine's layout, and
    stripping it would read as a bug in a clone laid out differently.
    """
    if checkout.worktree is None:
        return checkout.branch
    return f"{checkout.worktree.name}{HOLDER_SEPARATOR}{checkout.branch}"
