"""What rests on one claim, by edge and in prose.

Claims are addressable — ``ADR-0001#r1`` — so that another record can
rest on one claim rather than on a whole decision. The question this
answers is the one that matters when a measurement turns out to be
wrong: everything built on it, before anyone re-derives anything.

A reference is either a typed edge, where the record wrote
``depends_on: [ADR-0001#r1]``, or the same token in another record's
prose. The two are kept apart in the answer because they are not worth
the same: an edge is a claim about reasoning that a tool can traverse,
and a mention is a sentence somebody wrote.

The prose scan reads the body only. A claim token in the frontmatter is
a typed edge and is already reported as one, so scanning the whole file
would put every edge in both halves of an answer whose point is to keep
them apart.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import AdrError
from .model import Claim, Corpus, Record, Reference


@dataclass(frozen=True)
class EdgeReference:
    """A record that rests on the claim through a typed edge."""

    record_id: str
    title: str
    edge: str


@dataclass(frozen=True)
class ProseReference:
    """A record whose prose names the claim, and where it says it."""

    record_id: str
    path: str
    line: int
    text: str


@dataclass(frozen=True)
class RestsOn:
    """One claim, and everything that references it."""

    record: Record
    claim: Claim
    edges: tuple[EdgeReference, ...] = ()
    prose: tuple[ProseReference, ...] = ()

    @property
    def reference(self) -> str:
        return f"{self.record.id}#{self.claim.id}"


def rests_on(corpus: Corpus, text: str) -> RestsOn:
    """Everything that references one claim.

    Args:
        corpus: the loaded records.
        text: the claim, as an edge writes it — ``ADR-0001#r1``.

    Returns:
        The claim itself and the two kinds of reference to it, each in
        corpus order.

    Raises:
        AdrError: the reference names no claim, names a record that is
            not there, or names a claim that record has not got. Each
            message lists what the record does have, so the next
            invocation is one edit away.
    """
    reference = Reference.parse(text)
    record = corpus.record(reference.record_id)
    if record is None:
        raise AdrError(
            f"no record with id '{reference.record_id}'; "
            f"'bin/cairn adr list' names every one"
        )
    if reference.claim_id is None:
        raise AdrError(
            f"{record.id} names no claim. Ask for one of "
            f"{_claim_ids(record)}, as in {record.id}#{_first(record)}"
        )
    claim = record.claim(reference.claim_id)
    if claim is None:
        raise AdrError(
            f"{record.id} has no claim '{reference.claim_id}'; "
            f"its claims are {_claim_ids(record)}"
        )
    return RestsOn(record=record, claim=claim,
                   edges=_edge_references(corpus, record, claim),
                   prose=_prose_references(corpus, record, claim))


def _edge_references(corpus: Corpus, record: Record,
                     claim: Claim) -> tuple[EdgeReference, ...]:
    """Every typed edge whose reference carries this claim's id."""
    return tuple(
        EdgeReference(record_id=other.id, title=other.title, edge=kind)
        for other in corpus.ordered if other.id != record.id
        for kind in corpus.vocabulary.edge_kinds
        for reference in other.references(kind)
        if reference.claim_id == claim.id
        and reference.record_id.upper() == record.id.upper()
    )


def _prose_references(corpus: Corpus, record: Record,
                      claim: Claim) -> tuple[ProseReference, ...]:
    """Every body naming the token, with the line that names it.

    The owning record is skipped: a claim's own record does not rest on
    it, and the question is what else would have to be re-read.
    """
    token = _token(record, claim)
    return tuple(found
                 for other in corpus.ordered if other.id != record.id
                 for found in _mentions(other, token))


def _mentions(record: Record, token: re.Pattern) -> tuple[ProseReference,
                                                          ...]:
    return tuple(
        ProseReference(record_id=record.id, path=record.path,
                       line=record.body_line_offset + offset,
                       text=line.strip())
        for offset, line in enumerate(record.body.splitlines())
        if token.search(line)
    )


def _token(record: Record, claim: Claim) -> re.Pattern:
    """``ADR-0001#r1``, and not the ``#r12`` that starts the same way."""
    return re.compile(f"{re.escape(record.id)}#{re.escape(claim.id)}"
                      r"(?![0-9])")


def _claim_ids(record: Record) -> str:
    return " ".join(claim.id for claim in record.rationale) or "(none)"


def _first(record: Record) -> str:
    return record.rationale[0].id if record.rationale else "r1"
