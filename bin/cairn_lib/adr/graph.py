"""Edges in both directions, over the corpus and into the roadmap.

Only the forward half of an edge is ever written down
(``doc/adr/00-RULES.md``). The reverse is computed here, which is what
keeps the two from disagreeing: writing ``refined_by`` beside ``refines``
would make one of them wrong the first time somebody edited only one.

``derives_from`` has a second forward end that is not a record at all.
A principle names no task; the task carries ``derives_from: [P00N]`` in
its ``00-meta.yml``, so "what came out of this principle" is a question
about the work records — which cairn does not hold. The answer arrives
from ``provider.deriving`` and is carried through as it came; this
module only puts it beside the edges it did compute.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from ..provider import TaskLink
from .model import Corpus, Record


@dataclass(frozen=True)
class Link:
    """One end of one edge, named for a reader.

    ``title`` is empty when the reference names a record the corpus has
    not got. The link is still reported — a dangling edge is a thing to
    see, and ``check`` is what calls it a defect.
    """

    kind: str
    record_id: str
    title: str = ""
    claim_id: str | None = None

    @property
    def reference(self) -> str:
        """The reference as a record file writes it."""
        if self.claim_id is None:
            return self.record_id
        return f"{self.record_id}#{self.claim_id}"


@dataclass(frozen=True)
class Graph:
    """Everything one record is joined to, both ways.

    ``forward`` and ``reverse`` are keyed by the edge kind as
    ``schema.yml`` names it, so a fifth kind added there is carried
    without a field being added here.
    """

    record: Record
    forward: Mapping[str, tuple[Link, ...]]
    reverse: Mapping[str, tuple[Link, ...]]
    tasks: tuple[TaskLink, ...] = ()


def graph_of(corpus: Corpus, record: Record,
             tasks: tuple[TaskLink, ...] = ()) -> Graph:
    """Both directions of every edge kind, for one record.

    Args:
        corpus: the loaded records; the reverse edges are a scan over
            all of them.
        record: the record to describe.
        tasks: the tasks deriving from it, as ``provider.deriving``
            answered. Empty for a caller that did not ask, which is
            every command except ``graph``.

    Returns:
        A :class:`Graph` whose two mappings carry every edge kind the
        schema declares, each possibly empty.
    """
    return Graph(record=record,
                 forward=_forward(corpus, record),
                 reverse=_reverse(corpus, record),
                 tasks=tasks)


def _forward(corpus: Corpus,
             record: Record) -> Mapping[str, tuple[Link, ...]]:
    return {kind: tuple(_link(corpus, kind, reference.record_id,
                              reference.claim_id)
                        for reference in record.references(kind))
            for kind in corpus.vocabulary.edge_kinds}


def _reverse(corpus: Corpus,
             record: Record) -> Mapping[str, tuple[Link, ...]]:
    """Who points at this record, per edge kind.

    One pass over the corpus per kind is 35 records times four, which is
    cheaper than the index it would take to avoid it.
    """
    found: dict[str, tuple[Link, ...]] = {}
    for kind in corpus.vocabulary.edge_kinds:
        found[kind] = tuple(
            Link(kind=kind, record_id=other.id, title=other.title,
                 claim_id=reference.claim_id)
            for other in corpus.ordered
            for reference in other.references(kind)
            if _names(reference.record_id, record.id)
        )
    return found


def _link(corpus: Corpus, kind: str, record_id: str,
          claim_id: str | None) -> Link:
    target = corpus.record(record_id)
    return Link(kind=kind, record_id=record_id,
                title="" if target is None else target.title,
                claim_id=claim_id)


def _names(reference_id: str, record_id: str) -> bool:
    return reference_id.strip().upper() == record_id.strip().upper()
