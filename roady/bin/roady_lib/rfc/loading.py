"""Read the store's RFCs, their vocabulary and the board's task ids.

Nothing here judges and nothing here writes. A header that will not
parse is carried as :class:`Unreadable` rather than raised, so one
broken file is one finding and every other RFC is still read. A field
of the wrong shape — a list where a word belongs — is read into the
typed half as empty; the raw mapping beside it is what the checker
judges.

The board is read as directory names under ``tasks/``, not through
``load_roadmap``: an RFC's ``blocks`` asks whether a task exists, and a
store with no task at all is a valid answer to that — every id is then
not on the board — where ``load_roadmap`` refuses it.
"""

from __future__ import annotations

import os
from pathlib import Path

from ..documents import MalformedDocument, parse
from ..roadmap.schema import load_schema
from ..task.ids import task_id_in
from ..task.tiers import TASKS_DIRECTORY
from .errors import RfcError
from .model import (
    Answer,
    Earlier,
    Option,
    Records,
    Reviewer,
    Rfc,
    Unreadable,
    Vocabulary,
)
from .schema import BODY_FILE, META_FILE, RfcSchema, rfc_schema


def load_rfc_schema(store: Path) -> RfcSchema:
    """The ``rfc:`` section of the store's ``schema.yml``.

    Raises:
        RoadmapError: ``schema.yml`` is missing or unreadable.
        RfcError: it has no ``rfc:`` section, or an incomplete one.
    """
    return rfc_schema(load_schema(store))


def load_rfcs(store: Path, schema: RfcSchema) -> Records:
    """Every directory under the store's RFC directory, read.

    Args:
        store: the store, holding ``schema.yml``.
        schema: the section, for the directory's name.

    Returns:
        The RFCs in directory-name order, the ones that could not be
        read, and every directory name. No RFC directory is no RFC.
    """
    root = store / schema.directory
    if not root.is_dir():
        return Records()
    directories = sorted(child for child in root.iterdir()
                         if child.is_dir())
    rfcs, unreadable = [], []
    for directory in directories:
        read = _read(store, directory)
        (unreadable if isinstance(read, Unreadable) else rfcs).append(read)
    return Records(tuple(rfcs), tuple(unreadable),
                   tuple(directory.name for directory in directories))


def load_vocabulary(store: Path, schema: RfcSchema) -> Vocabulary:
    """The words the schema's vocabulary keys compare against.

    Each key is a mapping of word to what it means; only the words are
    read. A file that is not there, or a key it does not declare, is
    left out of ``words``, which is how the checker knows not to
    compare.

    Raises:
        RfcError: the file is there and is not a mapping of mappings.
    """
    path = store / schema.directory / schema.vocabulary_file
    source = path.relative_to(store).as_posix()
    if not path.is_file():
        return Vocabulary(source, present=False)
    document = _vocabulary_document(path)
    words = {}
    for key in schema.vocabularies:
        if key not in document:
            continue
        declared = document[key] or {}
        if not isinstance(declared, dict):
            raise RfcError(
                f"{path}: {key} is not a mapping of word to what it "
                f"means, as 'hard-to-undo: going back costs more'")
        words[key] = frozenset(str(word) for word in declared)
    return Vocabulary(source, present=True, words=words)


def board_ids(store: Path) -> frozenset[str]:
    """Every task id a directory under ``tasks/`` claims, any tier."""
    found = set()
    for _, directories, _ in os.walk(store / TASKS_DIRECTORY):
        found.update(task_id for task_id in map(task_id_in, directories)
                     if task_id is not None)
    return frozenset(found)


def _read(store: Path, directory: Path) -> Rfc | Unreadable:
    """One RFC directory's header, or why it could not be read."""
    meta = directory / META_FILE
    where = meta.relative_to(store).as_posix()
    name = directory.name
    try:
        header = parse(meta.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Unreadable(where, name, f"no {META_FILE}")
    except (OSError, MalformedDocument) as error:
        return Unreadable(where, name, f"cannot be read: {error}")
    if not isinstance(header, dict):
        return Unreadable(where, name, "does not hold a YAML mapping")
    return _rfc(header, directory, store)


def _rfc(header: dict, directory: Path, store: Path) -> Rfc:
    return Rfc(
        id=_text(header.get("id")),
        name=directory.name,
        path=directory.relative_to(store).as_posix(),
        title=_text(header.get("title")),
        why=_text(header.get("why")),
        state=_text(header.get("state")),
        signals=_texts(header.get("signals")),
        tasks=_texts(header.get("tasks")),
        blocks=_texts(header.get("blocks")),
        related=_texts(header.get("related")),
        options=tuple(_option(entry)
                      for entry in _mappings(header.get("options"))),
        recommendation=_text(header.get("recommendation")),
        reviewers=tuple(reviewer_of(entry)
                        for entry in _mappings(header.get("reviewers"))),
        answer=_answer(header.get("answer")),
        becomes_artifact=_texts(header.get("becomes_artifact")),
        header=header,
        has_body=(directory / BODY_FILE).is_file(),
    )


def _option(entry: dict) -> Option:
    return Option(key=_text(entry.get("key")),
                  summary=_text(entry.get("summary")),
                  gains=_text(entry.get("gains")),
                  costs=_text(entry.get("costs")),
                  why_not=_text(entry.get("why_not")))


def reviewer_of(entry: dict) -> Reviewer:
    """One reviewer row, typed; a writer re-reads the row it fills."""
    return Reviewer(perspective=_text(entry.get("perspective")),
                    kind=_text(entry.get("kind")),
                    role=_text(entry.get("role")),
                    verdict=_text(entry.get("verdict")),
                    comment=_text(entry.get("comment")),
                    date=_text(entry.get("date")),
                    recorded_by=_text(entry.get("recorded_by")),
                    option=_text(entry.get("option")),
                    history=tuple(_earlier(earlier) for earlier
                                  in _mappings(entry.get("history"))))


def _earlier(entry: dict) -> Earlier:
    return Earlier(verdict=_text(entry.get("verdict")),
                   option=_text(entry.get("option")),
                   comment=_text(entry.get("comment")),
                   date=_text(entry.get("date")),
                   recorded_by=_text(entry.get("recorded_by")))


def _answer(value) -> Answer | None:
    if not isinstance(value, dict):
        return None
    return Answer(chosen=_text(value.get("chosen")),
                  rationale=_text(value.get("rationale")),
                  date=_text(value.get("date")))


def _vocabulary_document(path: Path) -> dict:
    try:
        document = parse(path.read_text(encoding="utf-8"))
    except (OSError, MalformedDocument) as error:
        raise RfcError(f"Cannot read {path}: {error}") from error
    if not isinstance(document, dict):
        raise RfcError(f"{path} does not hold a YAML mapping of words")
    return document


def _text(value) -> str:
    """A scalar as text. A block scalar keeps its inner lines; only the
    newline YAML ends it with goes."""
    if value is None or isinstance(value, (dict, list)):
        return ""
    return str(value).strip()


def _texts(value) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(text for text in map(_text, value) if text)


def _mappings(value) -> tuple[dict, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(entry for entry in value if isinstance(entry, dict))
