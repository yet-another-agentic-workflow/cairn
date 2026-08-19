"""The one thing cairn asks the tool that holds the work records.

Two questions, and cairn owns neither answer. ``context`` asks which
unfinished tasks are already in a path, and ``adr graph`` asks which
tasks derive from a record. Both are statements about tasks, so both
belong to the roadmap tool — and both used to be an import, which is
what made the two halves one program.

They are a command call instead. ``cairn.yml`` names the provider and
the store, cairn runs it, and the answer comes back as JSON:

    roady task touching <path>... --json --roadmap <store>
    roady task deriving <ID> --json --roadmap <store>

A command rather than an import, and JSON rather than a Python object,
because the two tools ship separately: a project may adopt either one
alone, and a provider that is not roady is a different command printing
the same two documents. That is why there is no adapter class here and
no registry — the seam is the command line, and this module is the one
place that knows it.

**Absent is not fatal.** A missing provider, a non-zero exit, output
that will not parse: each one costs the section it would have filled,
and says so on stderr. Every caller here has four other sections to
print, and a tool that dies because an optional neighbour is absent is
worse than one that says so.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from .configuration import Configuration

# How long the provider may take before cairn stops waiting for it. It
# reads a directory of small files; a call that has not answered by now
# is one that never will.
TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class Touch:
    """One unfinished task whose text names a path the query reaches."""

    id: str
    status: str
    title: str
    path: str
    matched: tuple[str, ...] = ()


@dataclass(frozen=True)
class TaskLink:
    """One task whose ``derives_from`` names a record."""

    id: str
    status: str
    title: str


@dataclass(frozen=True)
class Answer:
    """What the provider said, and what it could not say.

    ``warnings`` is never a reason to stop: a caller prints them on
    stderr and prints its answer anyway.
    """

    touching: dict[str, tuple[Touch, ...]] = field(default_factory=dict)
    deriving: tuple[TaskLink, ...] = ()
    warnings: tuple[str, ...] = ()


def touching(configuration: Configuration,
             paths: Sequence[str]) -> Answer:
    """Which unfinished tasks are already in each of these paths.

    Args:
        configuration: names the provider and the store to ask about.
        paths: the queried paths, repo-relative. All of them in one
            call: the provider reads the whole store to answer any of
            them.

    Returns:
        An :class:`Answer` whose ``touching`` maps each queried path to
        its tasks. A path the provider said nothing about maps to
        nothing, which is the same answer as no tasks.
    """
    document, warnings = _asked(configuration, "touching", *paths)
    if document is None:
        return Answer(warnings=warnings)
    found = {}
    for entry in _list(document, "paths"):
        query = entry.get("path")
        if isinstance(query, str):
            found[query] = tuple(_touch(task)
                                 for task in _list(entry, "tasks"))
    return Answer(touching=found, warnings=warnings)


def deriving(configuration: Configuration, record_id: str) -> Answer:
    """Which tasks derive from this record.

    Args:
        configuration: names the provider and the store to ask about.
        record_id: the record, in any case; the provider folds it.

    Returns:
        An :class:`Answer` whose ``deriving`` carries one link per task,
        in the order the provider gave them.
    """
    document, warnings = _asked(configuration, "deriving", record_id)
    if document is None:
        return Answer(warnings=warnings)
    return Answer(deriving=tuple(_link(task)
                                 for task in _list(document, "tasks")),
                  warnings=warnings)


def _asked(configuration: Configuration, command: str,
           *arguments: str) -> tuple[dict | None, tuple[str, ...]]:
    """Run one provider command; the document, or why there is none."""
    provider = configuration.roadmap_provider
    executable = _executable(provider)
    if executable is None:
        return None, (f"{provider} was not found; the tasks it answers "
                      f"for are missing from this answer",)
    argv = [executable, "task", command, *arguments, "--json",
            "--roadmap", str(configuration.roadmap_store)]
    try:
        completed = subprocess.run(argv, capture_output=True, text=True,
                                   check=False, timeout=TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as error:
        return None, (f"{provider} could not be run: {error}",)
    if completed.returncode != 0:
        return None, (f"{provider} exited {completed.returncode}: "
                      f"{_first_line(completed.stderr)}",)
    try:
        document = json.loads(completed.stdout)
    except ValueError as error:
        return None, (f"{provider} printed something this cairn cannot "
                      f"read: {error}",)
    if not isinstance(document, dict):
        return None, (f"{provider} printed {type(document).__name__}, "
                      f"not an object",)
    return document, ()


def _executable(provider: str) -> str | None:
    """Where the provider is: on the path, or beside cairn itself.

    The path is the answer that carries: installed, the two tools are
    two links in one directory. The fallback covers a layout that puts
    them side by side and is not a configuration key, because "next to
    the tool asking" needs no declaring. It does not fire in this
    checkout — roady is nested under ``roady/`` — which is why
    ``README.md`` says to link both or neither.
    """
    found = shutil.which(provider)
    if found is not None:
        return found
    beside = Path(sys.argv[0]).resolve().parent / provider
    return str(beside) if beside.is_file() else None


def _touch(task) -> Touch:
    return Touch(id=_text(task, "id"), status=_text(task, "status"),
                 title=_text(task, "title"), path=_text(task, "path"),
                 matched=tuple(str(glob)
                               for glob in _values(task, "matched")))


def _link(task) -> TaskLink:
    return TaskLink(id=_text(task, "id"), status=_text(task, "status"),
                    title=_text(task, "title"))


def _list(document, key: str) -> tuple[dict, ...]:
    """One list of objects out of a document that may hold neither."""
    found = document.get(key) if isinstance(document, dict) else None
    if not isinstance(found, list):
        return ()
    return tuple(entry for entry in found if isinstance(entry, dict))


def _values(document, key: str) -> tuple:
    found = document.get(key) if isinstance(document, dict) else None
    return tuple(found) if isinstance(found, list) else ()


def _text(document, key: str) -> str:
    found = document.get(key) if isinstance(document, dict) else None
    return "" if found is None else str(found)


def _first_line(text: str) -> str:
    """What the provider said about its own failure, in one line."""
    stripped = text.strip()
    return stripped.splitlines()[0] if stripped else "no message"
