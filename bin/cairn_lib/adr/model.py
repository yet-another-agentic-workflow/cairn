"""The record corpus: decisions, principles, and what they point at.

Everything here is read-only and frozen. A record's frontmatter is the
data; its prose is the record. Both are kept — the fields so that a
program can narrow 35 records to the four that bind a path, the body so
that the claim scan has something to read.

Edges are held as a mapping keyed by edge kind rather than as four named
attributes, because the kinds are declared in ``doc/adr/schema.yml`` and
a fifth one there must not need a field here to be traversed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from .globs import overlaps

# What the reverse of each edge is called. ``doc/adr/00-RULES.md`` names
# the first three; the reverse of ``derives_from`` is ``derives``, which
# is the field a principle used to carry before the reverse was
# computed. A kind with no entry here reports as "reverse of <kind>",
# so a fifth edge kind is readable before anyone names its reverse.
REVERSE_NAMES = {
    "refines": "refined by",
    "depends_on": "depended on by",
    "supersedes": "superseded by",
    "derives_from": "derives",
}

# A record id, then optionally the claim inside it: ``ADR-0001#r1``.
_REFERENCE = re.compile(r"^(?P<record>[^#\s]+)(?:#(?P<claim>[^#\s]+))?$")


def reverse_name(kind: str) -> str:
    """What the reverse of an edge kind is called, for a reader."""
    return REVERSE_NAMES.get(kind, f"reverse of {kind}")


@dataclass(frozen=True)
class Reference:
    """A record id, and optionally one claim inside it.

    The suffix is optional everywhere an edge is written, so this parses
    ``ADR-0001`` and ``ADR-0001#r1`` alike. ``claim_id`` is ``None`` for
    an edge that rests on the whole record.
    """

    record_id: str
    claim_id: str | None = None

    @classmethod
    def parse(cls, text: str) -> "Reference":
        """Read one reference as a record file writes it.

        Args:
            text: ``ADR-0001`` or ``ADR-0001#r1``, with any surrounding
                whitespace.

        Returns:
            The reference. A token this cannot split — an empty string,
            two ``#`` — keeps its whole text as the record id, so that
            ``check`` reports it as a reference to a record that does
            not exist rather than swallowing it here.
        """
        stripped = text.strip()
        found = _REFERENCE.match(stripped)
        if found is None:
            return cls(record_id=stripped)
        return cls(record_id=found.group("record"),
                   claim_id=found.group("claim"))

    def __str__(self) -> str:
        if self.claim_id is None:
            return self.record_id
        return f"{self.record_id}#{self.claim_id}"


@dataclass(frozen=True)
class Claim:
    """One entry of ``rationale``: what the record actually rests on.

    ``kind`` is the field that decides what an agent may do with the
    record, which is why it is named rather than left in ``fields``.
    """

    id: str
    kind: str
    claim: str
    evidence: str | None = None
    owner: str | None = None
    fields: Mapping = field(default_factory=dict, compare=False,
                            repr=False)


@dataclass(frozen=True)
class Alternative:
    """What was considered and rejected, with the reason it lost."""

    name: str
    rejected_because: str


@dataclass(frozen=True)
class Record:
    """One decision or principle, as its file was written.

    ``frontmatter`` keeps the whole mapping so that a field added to the
    schema reaches ``check`` without this class learning about it, and
    ``frontmatter_text`` keeps it as written so that a comment inside it
    — the derived-edges line — is still there to be looked for.
    """

    id: str
    kind: str
    title: str
    area: str
    status: str
    decided: str
    binds: tuple[str, ...] = ()
    rationale: tuple[Claim, ...] = ()
    alternatives: tuple[Alternative, ...] = ()
    edges: Mapping[str, tuple[Reference, ...]] = field(
        default_factory=dict)
    built: str | None = None
    built_note: str | None = None
    revised: tuple[str, ...] = ()
    detail: tuple[str, ...] = ()
    path: str = ""
    frontmatter: Mapping = field(default_factory=dict, compare=False,
                                 repr=False)
    frontmatter_text: str = field(default="", compare=False, repr=False)
    body: str = field(default="", compare=False, repr=False)

    @property
    def is_decision(self) -> bool:
        return self.kind == "decision"

    @property
    def number(self) -> str:
        """The id without its kind prefix: ``ADR-0012`` gives ``0012``.

        It is what the ADR index puts in its first column, and what the
        file name starts with for a decision.
        """
        _, _, tail = self.id.partition("-")
        return tail or self.id

    @property
    def file_name(self) -> str:
        """The record's own file name, for a link from its index."""
        return Path(self.path).name

    @property
    def body_line_offset(self) -> int:
        """Which file line the body's first line is, counting from 1.

        The two fences and the frontmatter sit above it, so a hit found
        in the prose can be reported at the line a reader would open.
        """
        return self.frontmatter_text.count("\n") + 3

    def claim(self, claim_id: str) -> Claim | None:
        """The claim with this id, or ``None`` when the record has none.

        Args:
            claim_id: a claim id as an edge writes it, ``r1``.
        """
        for entry in self.rationale:
            if entry.id == claim_id:
                return entry
        return None

    def references(self, kind: str) -> tuple[Reference, ...]:
        """Everything this record's ``kind`` edge points at."""
        return self.edges.get(kind, ())

    def binding_globs(self, query: str) -> tuple[str, ...]:
        """The ``binds`` entries that could cover this path.

        Args:
            query: a file or a directory, repo-relative. It does not
                have to exist — the caller is routinely about to write
                it.

        Returns:
            The globs that overlap the query, in the order the record
            wrote them. Empty means this record does not bind it.
        """
        return tuple(glob for glob in self.binds
                     if overlaps(glob, query))


@dataclass(frozen=True)
class Unreadable:
    """A file in a record directory that could not be read as one.

    It is kept beside the records rather than raised, so that ``check``
    can report it as a finding and every other command can answer the
    question it was asked with a warning attached.
    """

    path: str
    reason: str


@dataclass(frozen=True)
class Vocabulary:
    """What ``schema.yml`` and ``areas.yml`` declare, as data.

    ``check`` compares records against this rather than against a copy
    of the schema in code, so adding a field to the schema does not need
    a code change to stop ``check`` calling it unknown.
    """

    required_fields: tuple[str, ...] = ()
    optional_fields: tuple[str, ...] = ()
    directories: Mapping[str, str] = field(default_factory=dict)
    kind_fields: Mapping[str, str] = field(default_factory=dict)
    required_kind_fields: tuple[str, ...] = ()
    allowed: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    types: Mapping[str, str] = field(default_factory=dict)
    min_items: Mapping[str, int] = field(default_factory=dict)
    claim_fields: tuple[str, ...] = ()
    required_claim_fields: tuple[str, ...] = ()
    claim_kinds: tuple[str, ...] = ()
    claim_id_pattern: str = ""
    edge_kinds: tuple[str, ...] = ()
    areas: tuple[str, ...] = ()

    @property
    def known_fields(self) -> tuple[str, ...]:
        """Every field a record may carry, in declaration order."""
        return (*self.required_fields, *self.kind_fields,
                *self.optional_fields)

    @property
    def date_fields(self) -> tuple[str, ...]:
        """The fields whose values have to parse as a date."""
        return tuple(name for name, declared in self.types.items()
                     if declared in ("date", "list<date>"))


@dataclass(frozen=True)
class Corpus:
    """Every record below the two directories, indexed by id.

    ``vocabulary`` travels with the records because the schema is what
    says which fields are edges, and a corpus read without it could not
    be traversed at all.
    """

    root: Path
    records: dict[str, Record]
    vocabulary: Vocabulary = field(default_factory=Vocabulary)
    unreadable: tuple[Unreadable, ...] = ()

    def record(self, record_id: str) -> Record | None:
        """The record with this id, in any case; ``p001`` finds ``P001``.

        Answering with ``None`` rather than raising, because what an
        unknown id means is the caller's to say.
        """
        return self.records.get(record_id.strip().upper())

    @property
    def ordered(self) -> tuple[Record, ...]:
        """Every record in file order: the decisions, then the
        principles."""
        return tuple(self.records.values())

    @property
    def decisions(self) -> tuple[Record, ...]:
        return tuple(record for record in self.ordered
                     if record.is_decision)

    def binding(self, query: str) -> tuple[tuple[Record,
                                                 tuple[str, ...]], ...]:
        """Every record with a ``binds`` glob that could cover this path.

        The filter P001 says an agent should never compute for itself.
        It sits on the corpus rather than in a command because two
        commands ask it — ``adr for``, and ``cairn context`` — and two
        loops would drift in exactly the cases that are hard to notice.

        Args:
            query: a file or a directory, repo-relative. It does not
                have to exist; asking about a file you are adding is the
                main case.

        Returns:
            One pair per matching record, in file order: the record, and
            the globs that brought it in. Empty means nothing binds it.
        """
        found = ((record, record.binding_globs(query))
                 for record in self.ordered)
        return tuple((record, globs) for record, globs in found if globs)
