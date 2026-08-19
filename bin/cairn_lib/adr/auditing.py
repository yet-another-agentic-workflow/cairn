"""What has been judged for meaning, and what has not.

``check`` proves the graph is well-formed. Whether two decisions that
never reference each other in fact *contradict* each other is a question
about meaning, and no rule here answers it — that half is a skill's
(``skills/adr-audit.md``), per
[P001](../../../doc/principles/P001-tool-narrows-agent-argues.md).

What is deterministic is the bookkeeping around it: which records a pass
would be handed, which verdicts still describe the records they were
made about, and which records nothing has read. That is this module, and
it is the whole of cairn's share.

**Nothing here writes.** The ledger is written by the skill and read
here, which is what keeps the ``adr`` group's "no command writes"
property true while still giving the pass a memory.

The unit of a verdict is the *set* of records it names, never a pair. A
pair is a set of two, so the pair-wise selection the first sketch had is
still expressible if a heuristic ever arrives; today the only selection
is ``all``, and the ledger records that so a later scope is readable
beside it.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from .errors import AdrError
from .loading import read_yaml_mapping
from .model import Corpus, Record

# The only selection the tool makes today: every record, judged
# together. The field exists so that a narrower one has somewhere to say
# what it did, and so a ledger written under one scope stays readable
# under the next.
SCOPE_ALL = "all"

# How much of the digest a person compares by eye. Long enough that two
# records never collide, short enough to sit in a YAML line.
HASH_LENGTH = 12


@dataclass(frozen=True)
class Verdict:
    """One judgement, and the records it was made about.

    ``at`` is the mechanism: the hash each named record carried when the
    judgement was made. A verdict whose records all still hash the same
    is current, and any one of them moving makes it stale. That holds
    for a dismissal as much as for a finding, which is what stops a
    settled false alarm being re-argued every pass.
    """

    id: str
    kind: str
    records: tuple[str, ...]
    summary: str
    judged: str
    at: Mapping[str, str] = field(default_factory=dict)
    claims: tuple[str, ...] = ()


@dataclass(frozen=True)
class Pass:
    """One run of the skill: what it read, and what it cost.

    ``cost`` is carried as it was written rather than parsed into
    fields. What is worth recording about a pass is not settled yet, and
    a schema here would be guessing.
    """

    date: str
    scope: str
    read: Mapping[str, str] = field(default_factory=dict)
    cost: Mapping = field(default_factory=dict)


@dataclass(frozen=True)
class Ledger:
    """Every pass and every verdict, as the file holds them.

    A file that is not there is an empty ledger and not an error: a
    corpus nobody has audited yet is the normal first case, and it is
    the one the command has the most to say about.
    """

    path: Path
    passes: tuple[Pass, ...] = ()
    verdicts: tuple[Verdict, ...] = ()

    @property
    def exists(self) -> bool:
        return self.path.is_file()

    @property
    def read_hashes(self) -> Mapping[str, frozenset[str]]:
        """Every hash any pass has read, per record id.

        The union across passes rather than the newest pass alone: the
        question is whether this exact content has ever been judged, and
        a record reverted to what it said two passes ago has been.
        """
        found: dict[str, set[str]] = {}
        for entry in self.passes:
            for record_id, digest in entry.read.items():
                found.setdefault(record_id.upper(), set()).add(digest)
        return {record_id: frozenset(digests)
                for record_id, digests in found.items()}


@dataclass(frozen=True)
class Judged:
    """One verdict, checked against the corpus as it is now.

    ``moved`` and ``missing`` are kept apart because they mean different
    things to a reader: a record that was edited has to be re-judged,
    and a record that is gone means the verdict is about something that
    no longer exists.
    """

    verdict: Verdict
    moved: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()

    @property
    def is_current(self) -> bool:
        return not self.moved and not self.missing

    @property
    def reason(self) -> str:
        """Why this is stale, for one line of output."""
        changed = ", ".join(self.moved)
        gone = ", ".join(self.missing)
        if changed and gone:
            return f"{changed} changed; {gone} gone"
        if gone:
            return f"{gone} gone"
        return f"{changed} changed"


@dataclass(frozen=True)
class Audit:
    """What a pass would be handed, and what it has already settled."""

    scope: str
    ledger: Ledger
    records: tuple[Record, ...]
    hashes: Mapping[str, str]
    judged: tuple[Judged, ...]
    unread: tuple[Record, ...]

    @property
    def current(self) -> tuple[Judged, ...]:
        return tuple(entry for entry in self.judged if entry.is_current)

    @property
    def stale(self) -> tuple[Judged, ...]:
        return tuple(entry for entry in self.judged
                     if not entry.is_current)


def record_hash(root: Path, record: Record) -> str:
    """The record file's content, as a digest.

    The file's bytes rather than a normalised view of them: a whitespace
    edit re-opens the verdicts on that record, which is the cheap
    direction to be wrong in. The expensive one is a verdict that says
    "still valid" about prose somebody rewrote.

    Args:
        root: the repository the record's path hangs off.
        record: the record to hash.

    Raises:
        AdrError: the file the corpus was loaded from is no longer
            readable.
    """
    path = root / record.path
    try:
        content = path.read_bytes()
    except OSError as error:
        raise AdrError(f"Cannot read {path}: {error}") from error
    return hashlib.sha256(content).hexdigest()[:HASH_LENGTH]


def load_ledger(path: Path) -> Ledger:
    """Read the verdicts a previous pass wrote.

    Args:
        path: the ledger file, which does not have to exist.

    Returns:
        An empty ledger where the file is absent; otherwise what it
        holds, in the order it wrote it.

    Raises:
        AdrError: the file is there but will not parse, or one of its
            two lists is not a list.
    """
    if not path.is_file():
        return Ledger(path=path)
    document = read_yaml_mapping(path)
    return Ledger(
        path=path,
        passes=tuple(_pass(entry, path)
                     for entry in _entries(document, "passes", path)),
        verdicts=tuple(_verdict(entry, path)
                       for entry in _entries(document, "verdicts", path)),
    )


def audit(corpus: Corpus, ledger: Ledger) -> Audit:
    """Join the records against what has been judged about them.

    Args:
        corpus: every decision and principle. Principles are audited
            too: a principle a decision contradicts is exactly the find
            this exists for.
        ledger: what earlier passes recorded.

    Returns:
        Every record the scope hands over, each verdict marked current
        or stale, and the records no pass has read at their current
        content.
    """
    records = corpus.ordered
    hashes = {record.id: record_hash(corpus.root, record)
              for record in records}
    judged = tuple(_judge(verdict, hashes)
                   for verdict in ledger.verdicts)
    read = ledger.read_hashes
    unread = tuple(record for record in records
                   if hashes[record.id] not in read.get(record.id, ()))
    return Audit(scope=SCOPE_ALL, ledger=ledger, records=records,
                 hashes=hashes, judged=judged, unread=unread)


def _judge(verdict: Verdict, hashes: Mapping[str, str]) -> Judged:
    """One verdict against the corpus: what moved, and what is gone."""
    moved: list[str] = []
    missing: list[str] = []
    for record_id in verdict.records:
        current = hashes.get(record_id)
        if current is None:
            missing.append(record_id)
        elif verdict.at.get(record_id) != current:
            moved.append(record_id)
    return Judged(verdict=verdict, moved=tuple(moved),
                  missing=tuple(missing))


def _entries(document: dict, key: str, path: Path) -> tuple:
    """One of the ledger's two lists, or nothing where it is absent."""
    found = document.get(key)
    if found is None:
        return ()
    if not isinstance(found, list):
        raise AdrError(f"{path}: {key} is not a list")
    return tuple(found)


def _pass(entry, path: Path) -> Pass:
    mapping = _mapping(entry, path, "passes")
    return Pass(
        date=str(mapping.get("date", "")),
        scope=str(mapping.get("scope", SCOPE_ALL)),
        read=_digests(mapping.get("read"), path),
        cost=mapping.get("cost") or {},
    )


def _verdict(entry, path: Path) -> Verdict:
    mapping = _mapping(entry, path, "verdicts")
    return Verdict(
        id=str(mapping.get("id", "")),
        kind=str(mapping.get("kind", "")),
        records=_ids(mapping.get("records")),
        summary=str(mapping.get("summary", "")),
        judged=str(mapping.get("judged", "")),
        at=_digests(mapping.get("at"), path),
        claims=tuple(str(claim) for claim in mapping.get("claims") or ()),
    )


def _mapping(entry, path: Path, key: str) -> dict:
    if not isinstance(entry, dict):
        raise AdrError(f"{path}: an entry under {key} is not a mapping")
    return entry


def _digests(value, path: Path) -> Mapping[str, str]:
    """A record id to hash mapping, with the ids in one case."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise AdrError(f"{path}: expected a mapping of record to hash")
    return {str(key).upper(): str(digest)
            for key, digest in value.items()}


def _ids(value) -> tuple[str, ...]:
    """The record ids a verdict names, in one case, in the order given."""
    if value is None:
        return ()
    if isinstance(value, str):
        return (value.upper(),)
    return tuple(str(entry).upper() for entry in value)
