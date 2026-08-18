"""One queried path, and everything four groups say about it.

The join, and nothing else. Each half is already a query somebody else
owns — ``Corpus.binding``, ``Architecture.owning``, ``Trap.binding_globs``
and, in another process, ``roady task touching`` — and this module asks
all four the same question and puts the answers in one object.

**Two questions about ownership, not one.** ``owning`` answers about a
file, ``overlapping`` about everything at or below a directory. The
first is asked first because it is the exact answer; the second is what
makes a query that names a directory, or a file nobody has written yet,
report something rather than nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from ..adr.model import Corpus, Record
from ..arch.model import Architecture, Registry, Slice, Trap
from ..provider import Touch


@dataclass(frozen=True)
class Answer:
    """Everything that governs one path.

    Every field is a list, and empty is an answer: no slice owns this,
    no record binds it, no trap is about it, nobody is in it. The
    renderer prints each of those as a line rather than as an omission.
    """

    query: str
    registry: Registry | None = None
    slices: tuple[Slice, ...] = ()
    records: tuple[tuple[Record, tuple[str, ...]], ...] = ()
    traps: tuple[tuple[Trap, tuple[str, ...]], ...] = ()
    tasks: tuple[Touch, ...] = ()

    @property
    def read_next(self) -> tuple[str, ...]:
        """The pages this answer points at, each named once.

        The slices' own documentation first, then the trap headings.
        Nothing here is inlined: the point of the command is to be the
        first thing read, not the only one.
        """
        pages = [path for entry in self.slices for path in entry.doc]
        pages.extend(trap.link for trap, _ in self.traps)
        return tuple(dict.fromkeys(pages))


def answer(query: str, corpus: Corpus, architecture: Architecture,
           touching: Mapping[str, Sequence[Touch]]) -> Answer:
    """Assemble the answer for one path.

    Args:
        query: a file or a directory, repo-relative. It does not have to
            exist — the file about to be written is the main case.
        corpus: the loaded decisions and principles.
        architecture: the loaded registries and traps.
        touching: the unfinished tasks in each queried path, keyed by
            the path, as the roadmap provider answered. A path it said
            nothing about has no tasks, which is also an answer.

    Returns:
        One :class:`Answer`. Nothing is filtered out of it and nothing
        is ranked: what matched, matched.
    """
    return Answer(
        query=query,
        registry=architecture.covering(query),
        slices=_slices(architecture, query),
        records=corpus.binding(query),
        traps=_traps(architecture, query),
        tasks=tuple(touching.get(query, ())),
    )


def _slices(architecture: Architecture, query: str) -> tuple[Slice, ...]:
    """The slice that owns this file, or every slice it could reach."""
    return (architecture.owning(query)
            or architecture.overlapping(query))


def _traps(architecture: Architecture,
           query: str) -> tuple[tuple[Trap, tuple[str, ...]], ...]:
    """Every readable trap whose binding could cover this path.

    A block that would not parse carries no binding to ask, and is
    ``arch check``'s to report rather than this command's to hide an
    answer behind.
    """
    found = ((trap, trap.binding_globs(query))
             for trap in architecture.traps if trap.reason is None)
    return tuple((trap, globs) for trap, globs in found if globs)
