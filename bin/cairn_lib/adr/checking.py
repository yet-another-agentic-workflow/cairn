"""Is the decision graph still well-formed?

Seven groups of rule over 35 records, deterministic and in
milliseconds, so that a broken graph cannot reach a commit unnoticed:

```text
file       the frontmatter, the id against the file name, the kind
           against the directory
fields     what a record must carry, must not carry, and may only say
claims     the rationale's ids, kinds and owners
edges      what an edge points at, and whether the graph is acyclic
supersede  the pair, and what still references the old record
paths      a binds glob matching nothing, a detail path that is not there
derived    the comment saying reverse edges are computed
```

The vocabularies come from ``doc/adr/schema.yml`` and ``doc/areas.yml``
rather than from constants here, so adding a field to the schema does
not need a code change to stop this calling it unknown. What stays in
code is the part a schema cannot express: the *meaning* of four of its
values, cycle detection, and the joins against the file system.

A finding is an answer, not a failure. Nothing here reads a record's
prose, and nothing here writes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import PurePosixPath
from typing import Iterable, Iterator, Sequence

from .globs import matches
from .model import Claim, Corpus, Record, Reference, Vocabulary

# The four values whose meaning is a rule rather than a vocabulary. The
# vocabulary itself is read from schema.yml, and a value outside it is
# already a finding — these are the ones this module has to *understand*
# to check the supersede pair and the deferred-part note.
ACCEPTED = "accepted"
SUPERSEDED = "superseded"
PARTIAL = "partial"
PREFERENCE = "preference"

# The edge whose target is expected to be superseded, so that the rule
# about referencing a superseded record does not fire on the record
# doing the superseding.
SUPERSEDES = "supersedes"

# What every record's frontmatter says about its own reverse edges.
#
# The command, without the prefix a reader happens to invoke it by.
# ``bin/cairn`` is how cairn is run inside its own checkout and resolves
# to nothing in a project that has it installed, so requiring that form
# would oblige every consuming project to write a path that does not
# work there. Any prefix satisfies the rule; naming the command is what
# it is about.
DERIVED_COMMENT = "cairn adr graph"

_WHITE, _GREY, _BLACK = 0, 1, 2


@dataclass(frozen=True)
class Finding:
    """One rule broken, and the file that carries it."""

    path: str
    rule: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


def check(corpus: Corpus,
          present: Sequence[str] = ()) -> tuple[Finding, ...]:
    """Every rule the corpus breaks, in file order.

    Args:
        corpus: the loaded records, with the vocabulary they were read
            against.
        present: every path the working tree holds, repo-relative.
            The ``paths`` rules are skipped when it is empty, because
            "no glob matches anything" is what an empty list would
            say.

    Returns:
        One finding per broken rule. Empty means the graph is
        well-formed.
    """
    known = frozenset(str(path).replace("\\", "/") for path in present)
    findings = list(_unreadable(corpus))
    for record in corpus.ordered:
        findings.extend(_file_rules(corpus.vocabulary, record))
        findings.extend(_field_rules(corpus.vocabulary, record))
        findings.extend(_claim_rules(corpus.vocabulary, record))
        findings.extend(_edge_rules(corpus, record))
        findings.extend(_supersede_rules(corpus, record))
        findings.extend(_path_rules(record, known))
        findings.extend(_derived_rules(record))
    findings.extend(_cycle_rules(corpus))
    return tuple(findings)


def _unreadable(corpus: Corpus) -> Iterator[Finding]:
    for entry in corpus.unreadable:
        yield Finding(entry.path, "file", entry.reason)


def _file_rules(vocabulary: Vocabulary,
                record: Record) -> Iterator[Finding]:
    """The id against the file name, the kind against the directory."""
    if not record.file_name.startswith(f"{record.number}-"):
        yield Finding(record.path, "file",
                      f"id {record.id} wants a file name starting "
                      f"'{record.number}-'")
    directory = vocabulary.directories.get(record.kind)
    here = PurePosixPath(record.path).parent.as_posix()
    if directory is not None and here != directory:
        yield Finding(record.path, "file",
                      f"kind '{record.kind}' belongs in {directory}/")


def _field_rules(vocabulary: Vocabulary,
                 record: Record) -> Iterator[Finding]:
    yield from _missing_fields(vocabulary, record)
    yield from _unknown_fields(vocabulary, record)
    yield from _enum_fields(vocabulary, record)
    yield from _kind_fields(vocabulary, record)
    yield from _short_lists(vocabulary, record)
    yield from _dates(vocabulary, record)


def _missing_fields(vocabulary: Vocabulary,
                    record: Record) -> Iterator[Finding]:
    for name in vocabulary.required_fields:
        if name not in record.frontmatter:
            yield Finding(record.path, "fields",
                          f"no {name}:, which every record carries")


def _unknown_fields(vocabulary: Vocabulary,
                    record: Record) -> Iterator[Finding]:
    known = frozenset(vocabulary.known_fields)
    for name in record.frontmatter:
        if name not in known:
            yield Finding(record.path, "fields",
                          f"unknown field '{name}'; schema.yml "
                          f"declares no such field")


def _enum_fields(vocabulary: Vocabulary,
                 record: Record) -> Iterator[Finding]:
    """A value outside what the schema, or doc/areas.yml, allows."""
    for name, allowed in vocabulary.allowed.items():
        value = record.frontmatter.get(name)
        if value is not None and str(value).strip() not in allowed:
            yield Finding(record.path, "fields",
                          f"{name}: '{value}' is not one of "
                          f"{', '.join(allowed)}")
    if record.area and record.area not in vocabulary.areas:
        yield Finding(record.path, "fields",
                      f"area: '{record.area}' is not in doc/areas.yml, "
                      f"which declares {', '.join(vocabulary.areas)}")


def _kind_fields(vocabulary: Vocabulary,
                 record: Record) -> Iterator[Finding]:
    """A field that belongs to one kind of record and not the other."""
    for name, kind in vocabulary.kind_fields.items():
        present = name in record.frontmatter
        if record.kind == kind:
            if not present and name in vocabulary.required_kind_fields:
                yield Finding(record.path, "fields",
                              f"no {name}:, which every {kind} carries")
        elif present:
            yield Finding(record.path, "fields",
                          f"{name}: belongs to a {kind}, and this is a "
                          f"{record.kind}")
    if record.built == PARTIAL and not record.built_note:
        yield Finding(record.path, "fields",
                      "built: partial with no built_note naming the "
                      "part that is missing")


def _short_lists(vocabulary: Vocabulary,
                 record: Record) -> Iterator[Finding]:
    """A list the schema says has to carry something."""
    for name, least in vocabulary.min_items.items():
        value = record.frontmatter.get(name)
        if isinstance(value, list) and len(value) < least:
            yield Finding(record.path, "fields",
                          f"{name}: has {len(value)} entries; "
                          f"schema.yml asks for {least}")


def _dates(vocabulary: Vocabulary,
           record: Record) -> Iterator[Finding]:
    for name in vocabulary.date_fields:
        for value in _values(record.frontmatter.get(name)):
            if not _is_date(value):
                yield Finding(record.path, "fields",
                              f"{name}: '{value}' does not parse as a "
                              f"date; YYYY-MM-DD")


def _claim_rules(vocabulary: Vocabulary,
                 record: Record) -> Iterator[Finding]:
    seen: set[str] = set()
    pattern = re.compile(vocabulary.claim_id_pattern or ".*")
    for claim in record.rationale:
        yield from _claim_fields(vocabulary, record, claim)
        if claim.id and pattern.match(claim.id) is None:
            yield Finding(record.path, "claims",
                          f"rationale id '{claim.id}' is not "
                          f"{vocabulary.claim_id_pattern}")
        if claim.id in seen:
            yield Finding(record.path, "claims",
                          f"rationale id '{claim.id}' is used twice; "
                          f"ids are unique within a record")
        seen.add(claim.id)
        yield from _claim_kind(vocabulary, record, claim)


def _claim_fields(vocabulary: Vocabulary, record: Record,
                  claim: Claim) -> Iterator[Finding]:
    for name in vocabulary.required_claim_fields:
        if name not in claim.fields:
            yield Finding(record.path, "claims",
                          f"a rationale entry has no {name}:")
    for name in claim.fields:
        if name not in vocabulary.claim_fields:
            yield Finding(record.path, "claims",
                          f"rationale {claim.id or '?'}: unknown field "
                          f"'{name}'")


def _claim_kind(vocabulary: Vocabulary, record: Record,
                claim: Claim) -> Iterator[Finding]:
    """The kind decides what an agent may do with the record, so a kind
    outside the vocabulary, or a preference with no owner, is a rule
    about authority rather than about tidiness."""
    if claim.kind and claim.kind not in vocabulary.claim_kinds:
        yield Finding(record.path, "claims",
                      f"rationale {claim.id}: kind '{claim.kind}' is "
                      f"not one of "
                      f"{', '.join(vocabulary.claim_kinds)}")
    if claim.kind == PREFERENCE and not claim.owner:
        yield Finding(record.path, "claims",
                      f"rationale {claim.id}: a preference carries an "
                      f"owner, and 'user' is the maintainer")


def _edge_rules(corpus: Corpus, record: Record) -> Iterator[Finding]:
    for kind in corpus.vocabulary.edge_kinds:
        for reference in record.references(kind):
            yield from _edge(corpus, record, kind, reference)


def _edge(corpus: Corpus, record: Record, kind: str,
          reference: Reference) -> Iterator[Finding]:
    target = corpus.record(reference.record_id)
    if target is None:
        yield Finding(record.path, "edges",
                      f"{kind}: '{reference}' names no record")
        return
    if target.id == record.id:
        yield Finding(record.path, "edges",
                      f"{kind}: '{reference}' names this record itself")
        return
    if reference.claim_id and target.claim(reference.claim_id) is None:
        yield Finding(record.path, "edges",
                      f"{kind}: '{reference}' names a claim "
                      f"{target.id} has not got")


def _supersede_rules(corpus: Corpus,
                     record: Record) -> Iterator[Finding]:
    """The pair, and what still leans on the record that lost."""
    successors = _superseding(corpus, record)
    if record.status == SUPERSEDED and not successors:
        yield Finding(record.path, "supersede",
                      "status: superseded, and no record supersedes it")
    if record.status == ACCEPTED and successors:
        yield Finding(record.path, "supersede",
                      f"status: accepted, and {successors[0]} "
                      f"supersedes it")
    if record.status != SUPERSEDED:
        return
    for other, kind in _leaning_on(corpus, record):
        yield Finding(other.path, "supersede",
                      f"{kind}: {record.id} is superseded; an accepted "
                      f"record should not rest on it")


def _superseding(corpus: Corpus, record: Record) -> tuple[str, ...]:
    return tuple(other.id for other in corpus.ordered
                 for reference in other.references(SUPERSEDES)
                 if reference.record_id.upper() == record.id.upper())


def _leaning_on(corpus: Corpus,
                record: Record) -> Iterator[tuple[Record, str]]:
    """Accepted records referencing this one by anything but
    ``supersedes``, which is the one edge whose target is meant to be
    superseded."""
    for other in corpus.ordered:
        if other.status != ACCEPTED:
            continue
        for kind in corpus.vocabulary.edge_kinds:
            if kind == SUPERSEDES:
                continue
            for reference in other.references(kind):
                if reference.record_id.upper() == record.id.upper():
                    yield other, kind


def _path_rules(record: Record,
                present: frozenset[str]) -> Iterator[Finding]:
    if not present:
        return
    for glob in record.binds:
        if not any(matches(glob, path) for path in present):
            yield Finding(record.path, "paths",
                          f"binds: '{glob}' matches no file in the "
                          f"working tree")
    for path in record.detail:
        if path not in present:
            yield Finding(record.path, "paths",
                          f"detail: '{path}' is not a file in the "
                          f"working tree")


def _derived_rules(record: Record) -> Iterator[Finding]:
    wanted = f"{DERIVED_COMMENT} {record.id}"
    if wanted not in record.frontmatter_text:
        yield Finding(record.path, "derived",
                      f"the frontmatter does not say reverse edges are "
                      f"derived; the comment above binds: names "
                      f"'{wanted}'")


def _cycle_rules(corpus: Corpus) -> list[Finding]:
    """Every cycle in the union of the edge kinds, as the way round it.

    The union rather than one kind at a time: all four edges point from
    the record that rests on something to the thing it rests on, so a
    cycle mixing two kinds is the same defect as one inside either.
    """
    colour: dict[str, int] = {}
    findings: list[Finding] = []
    seen: set[tuple[str, ...]] = set()
    for record in corpus.ordered:
        if colour.get(record.id, _WHITE) == _WHITE:
            _walk(corpus, record.id, colour, [], findings, seen)
    return findings


def _walk(corpus: Corpus, record_id: str, colour: dict[str, int],
          stack: list[str], findings: list[Finding],
          seen: set[tuple[str, ...]]) -> None:
    colour[record_id] = _GREY
    stack.append(record_id)
    for target in _targets(corpus, record_id):
        state = colour.get(target, _WHITE)
        if state == _GREY:
            _report_cycle(corpus, stack, target, findings, seen)
        elif state == _WHITE:
            _walk(corpus, target, colour, stack, findings, seen)
    stack.pop()
    colour[record_id] = _BLACK


def _targets(corpus: Corpus, record_id: str) -> tuple[str, ...]:
    """Every record this one points at, once each, in edge order."""
    record = corpus.record(record_id)
    if record is None:
        return ()
    found: list[str] = []
    for kind in corpus.vocabulary.edge_kinds:
        for reference in record.references(kind):
            target = corpus.record(reference.record_id)
            if target is not None and target.id != record.id:
                if target.id not in found:
                    found.append(target.id)
    return tuple(found)


def _report_cycle(corpus: Corpus, stack: list[str], target: str,
                  findings: list[Finding],
                  seen: set[tuple[str, ...]]) -> None:
    """One cycle, reported once and always from the same record.

    Rotated so that the lowest id starts it, because the same cycle
    reached from two directions is one defect and has to read as one.
    """
    ring = stack[stack.index(target):]
    start = ring.index(min(ring))
    rotated = tuple(ring[start:] + ring[:start])
    if rotated in seen:
        return
    seen.add(rotated)
    record = corpus.record(rotated[0])
    path = rotated[0] if record is None else record.path
    findings.append(Finding(path, "edges",
                            f"cycle: {' -> '.join(rotated)} -> "
                            f"{rotated[0]}"))


def _values(value) -> Iterable:
    if value is None:
        return ()
    if isinstance(value, list):
        return value
    return (value,)


def _is_date(value) -> bool:
    if isinstance(value, date):
        return True
    try:
        date.fromisoformat(str(value).strip())
    except ValueError:
        return False
    return True
