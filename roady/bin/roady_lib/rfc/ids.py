"""What an RFC id is, which directory claims one, and which is free next.

An RFC id is the schema's prefix and a number, ``RFC001``: the width
rule tasks use (``task.ids.format_id``), so ids sort the same way. The
pattern is built from the declared prefix and is anchored on it, so a
task directory never claims an RFC id and an RFC directory never claims
a task's, whose pattern is one letter and digits.

Who has claimed an id is the task sweep's question with another
pattern: every directory name under ``rfcs/`` in every working tree and
every branch of the store's repository. One past the highest, gaps
never reused, for the reason ``task.ids.next_free`` gives.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Sequence

from ..repository import repository_root
from ..task.ids import Claim, Sweep, format_id, sweep
from ..task.paths import repository_relative


def id_pattern(prefix: str) -> re.Pattern:
    """A directory name or a header id claiming an RFC id."""
    return re.compile(rf"^({re.escape(prefix)})([0-9]+)(?:-|$)")


def claimed_by(prefix: str) -> Callable[[str], str | None]:
    """What a directory name claims, as the sweep asks it.

    Args:
        prefix: the RFC id prefix the schema declares.

    Returns:
        A function from a name to the id it claims, or None.
    """
    pattern = id_pattern(prefix)

    def claim(name: str) -> str | None:
        found = pattern.match(name)
        return None if found is None else f"{found[1]}{found[2]}"

    return claim


def is_rfc_id(text: str, prefix: str) -> bool:
    """Is this the whole of an RFC id, and nothing after it?"""
    return re.fullmatch(rf"{re.escape(prefix)}[0-9]+", text) is not None


def directories_claiming(names: Sequence[str], prefix: str,
                         rfc_id: str) -> tuple[str, ...]:
    """The directory names that claim this id, in any case.

    Args:
        names: directory names under the RFC directory.
        prefix: the RFC id prefix.
        rfc_id: the id asked for; ``rfc1`` finds ``RFC001``.
    """
    claim = claimed_by(prefix)
    wanted = _number(rfc_id.strip().upper(), prefix)
    return tuple(name for name in names
                 if wanted is not None and claim(name) is not None
                 and _number(claim(name), prefix) == wanted)


def next_free(claims: Sequence[Claim], prefix: str) -> str:
    """One past the highest RFC number claimed anywhere.

    Args:
        claims: every claim the sweep found, remote refs included.
        prefix: the RFC id prefix.

    Returns:
        The next id, three digits wide; ``<prefix>001`` when nothing is
        claimed.
    """
    numbers = [number for number in
               (_number(claim.task_id, prefix) for claim in claims)
               if number is not None]
    return format_id(prefix, max(numbers, default=0) + 1)


def _number(rfc_id: str, prefix: str) -> int | None:
    """The number an id carries, so ``RFC1`` and ``RFC001`` compare."""
    found = id_pattern(prefix).match(rfc_id)
    return None if found is None else int(found[2])


def rfc_sweep(store: Path, directory: str, prefix: str) -> Sweep:
    """Every RFC id claimed in the repository that holds the store.

    The store's repository, as ``task.cli.store_sweep`` asks it, and
    for the same reason: that is where an RFC is committed.

    Args:
        store: the store, absolute.
        directory: the RFC directory inside it, as the schema names it.
        prefix: the RFC id prefix.

    Raises:
        RoadyError: git is not installed, or the store is in no working
            tree.
    """
    store = store.resolve()
    root = repository_root(store)
    return sweep(root, repository_relative(root, store / directory),
                 claimed_by(prefix))
