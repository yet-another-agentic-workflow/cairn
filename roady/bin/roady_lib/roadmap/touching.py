"""Which unfinished tasks are in this code. Nothing here writes.

"Is somebody else already in this file?" is the one question about a
path the roadmap can answer and nothing else can. It is answered by
reading what a task *says* — the path-like tokens in its description and
its plan — rather than by a field a task would have to be given.

A `touches:` field was weighed and rejected. It would be empty for every
task written before it, which is all of them; it would be only as true
as the last edit; and it would ask the author of a plan to write down
something the plan already says three times. The scan needs no backfill,
it is honest today, and where it is wrong it over-returns — which costs
a read rather than hiding a collision (P001).

A final task is not scanned. What is done, cancelled or deprecated is
not work anyone is in the middle of, and reading 53 archived directories
to say so would be the slow half of the answer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from ..globs import overlaps
from .loading import TASK_PLAN_FILE
from .model import Roadmap, Task

# A run of the characters a path is written with. A token is one of
# these carrying a separator: `frontend/lib/notes/**` is a path, `notes`
# is a word, and the separator is the whole test.
_TOKEN = re.compile(r"[\w./*-]+")
_SEPARATOR = "/"

# What markdown wraps a path in and a matcher must not see. A leading
# `**` is emphasis and would make the token match every query; a
# trailing one is a glob and is kept.
_LEADING = "*.-"
_TRAILING = ".,;:"


@dataclass(frozen=True)
class Mentions:
    """One task, and every path-like token its text holds."""

    task: Task
    tokens: tuple[str, ...] = ()


@dataclass(frozen=True)
class Touch:
    """One task whose text names a path the query could reach."""

    task: Task
    matched: tuple[str, ...]


def mentions(roadmap: Roadmap) -> tuple[Mentions, ...]:
    """Every unfinished task, and the paths it names, ordered by id.

    Read once and asked many times: a caller with four queried paths
    scans the roadmap once rather than four times.

    Args:
        roadmap: the loaded roadmap. Its ``root`` is where the plan
            files are read from; the description is already loaded.

    Returns:
        One entry per non-final task, including the ones that name no
        path at all — an empty token list is an answer.
    """
    ordered = sorted((task for task in roadmap.tasks.values()
                      if not task.is_final),
                     key=lambda task: task.id)
    return tuple(Mentions(task=task, tokens=_tokens(roadmap, task))
                 for task in ordered)


def touching(scanned: Sequence[Mentions], query: str) -> tuple[Touch, ...]:
    """The tasks whose text names a path this query could reach.

    Args:
        scanned: what :func:`mentions` read.
        query: a file or a directory, repo-relative; it does not have to
            exist.

    Returns:
        One :class:`Touch` per task, each carrying the tokens that
        brought it in — so a caller can see why a task came back, and
        dismiss a broad glob in one look.
    """
    found = ((entry.task, _matching(entry.tokens, query))
             for entry in scanned)
    return tuple(Touch(task=task, matched=matched)
                 for task, matched in found if matched)


def _matching(tokens: Sequence[str], query: str) -> tuple[str, ...]:
    return tuple(token for token in tokens if overlaps(token, query))


def _tokens(roadmap: Roadmap, task: Task) -> tuple[str, ...]:
    """Every distinct path-like token in what this task says.

    In first-seen order, because the first mention of a path is usually
    the one that says why it is there.
    """
    text = f"{task.description}\n{_plan(roadmap, task)}"
    found = (_cleaned(match) for match in _TOKEN.findall(text))
    return tuple(dict.fromkeys(token for token in found if token))


def _plan(roadmap: Roadmap, task: Task) -> str:
    """The task's plan, or "" for a task that has not been prepared."""
    path = roadmap.root / task.path / TASK_PLAN_FILE
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _cleaned(token: str) -> str:
    """One token without the markdown around it, or "" if it is none."""
    stripped = token.lstrip(_LEADING).rstrip(_TRAILING)
    if _SEPARATOR not in stripped:
        return ""
    return stripped
