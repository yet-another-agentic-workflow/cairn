"""Which tasks hold a term anywhere in their files: the duplicate search.

``task-create`` asks this before a task is written, and the board's own
listing cannot answer it: a title is one line, and an idea already
captured is usually captured in a description or a plan under other
words than the new title's. Every file of every task is read, in all
three tiers, because a finished or abandoned task is the duplicate most
easily missed — and the status on each line tells it from a live one.

The term is a **fixed string**, matched with case lowered and every run
of whitespace taken as one space, on both sides. A pattern language
would make ``F001.`` or ``(trash)`` mean something other than what was
typed, and the one asking is usually an agent pasting a phrase — which
the files hold wrapped at whatever column their writer chose. Nothing
here prints and nothing writes; the lines are handed back for the
command to print.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Sequence

from .listing import COLUMN_SEPARATOR
from .loading import RoadmapError
from .model import Roadmap, Task, natural_key


def holding(roadmap: Roadmap, term: str) -> tuple[Task, ...]:
    """Every task with a file holding ``term``, by id.

    A task whose id another directory claims too is searched as well:
    both are on the board, and either may be the duplicate being looked
    for.

    Raises:
        RoadmapError: the term is empty or only whitespace, which every
            file holds, or a task's file or directory could not be read.
    """
    if not term.strip():
        raise RoadmapError(
            "the term to search for is empty or whitespace, and every "
            "task holds that; name a word or a phrase"
        )
    wanted = _normalized(term)
    tasks = sorted((*roadmap.tasks.values(), *roadmap.duplicates),
                   key=lambda task: (natural_key(task.id), task.path))
    return tuple(task for task in tasks
                 if _holds(roadmap.root / task.path, wanted))


def search_lines(tasks: Sequence[Task]) -> list[str]:
    """One ``<id>  <status>  <title>`` line per task, columns aligned
    the way ``roadmap status`` aligns its own.

    A task with no title would end in the status column's padding, so
    the line is stripped on the right as ``status`` strips its own.
    """
    id_width = max((len(task.id) for task in tasks), default=0)
    status_width = max((len(task.status) for task in tasks), default=0)
    return [COLUMN_SEPARATOR.join((task.id.ljust(id_width),
                                   task.status.ljust(status_width),
                                   task.title)).rstrip()
            for task in tasks]


def _normalized(text: str) -> str:
    """Lower case, and every whitespace run one space.

    ``lower`` and not ``casefold``: folding makes "ß" match every "ss"
    and "ﬁ" every "fi", which no reader of "case is ignored" expects,
    and ``lower`` answers as ``grep -i`` does. The whitespace is what
    finds a phrase its file wraps across a line break.
    """
    return " ".join(text.lower().split())


def _holds(directory: Path, wanted: str) -> bool:
    """Whether any file below a task directory holds the normalized
    term.

    Every file is read before any is judged, so an unreadable one is an
    error whether or not a file sorted before it matched.
    """
    texts = [_normalized(_text(path)) for path in _files(directory)]
    return any(wanted in text for text in texts)


def _files(directory: Path) -> list[Path]:
    """Every regular file below a task directory, in path order.

    ``os.walk`` with an ``onerror`` rather than ``Path.rglob``, which
    passes over a directory it cannot list without a word: an unreadable
    subdirectory would answer "no task holds it", where an unreadable
    file is an error.
    """
    found = []
    for parent, _, names in os.walk(directory, onerror=_refuse):
        found.extend(Path(parent) / name for name in names)
    return sorted(path for path in found if path.is_file())


def _refuse(error: OSError) -> None:
    raise RoadmapError(
        f"Cannot read {error.filename}: {error}") from error


def _text(path: Path) -> str:
    """A file's text. Undecodable bytes are replaced rather than
    refused: a task may carry an attachment, and it holds no term."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        raise RoadmapError(f"Cannot read {path}: {error}") from error
