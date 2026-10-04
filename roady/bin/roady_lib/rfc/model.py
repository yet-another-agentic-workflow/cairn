"""What an RFC is once read: frozen values, and nothing that reads.

``Rfc`` carries its header twice. The typed fields are what a command
prints and counts; ``header`` is the mapping as the file held it, which
is what the checker judges — a field of the wrong shape is read into
the typed half as empty, and only the mapping still shows what it was.

A finding is the checker's answer, kept here because the layout prints
an RFC's errors beside the RFC.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

# The two severities. An error makes ``rfc check`` exit 2 and refuses a
# state move; a warning does neither.
ERROR = "error"
WARNING = "warning"


@dataclass(frozen=True)
class Option:
    """One answer on the table."""

    key: str
    summary: str
    gains: str
    costs: str
    why_not: str = ""


@dataclass(frozen=True)
class Earlier:
    """A verdict a row held before its current one."""

    verdict: str
    option: str = ""
    comment: str = ""
    date: str = ""
    recorded_by: str = ""


@dataclass(frozen=True)
class Reviewer:
    """One perspective's verdict, and who gave it.

    ``recorded_by`` is who wrote the row, which for a human's verdict
    is often not the human: nothing proves a person wrote a line, so
    the row says who did. ``option`` is the option an accept accepts.
    ``history`` holds the verdicts the row held before, oldest first:
    nothing recorded in a human's name is dropped.
    """

    perspective: str
    kind: str
    role: str
    verdict: str
    comment: str = ""
    date: str = ""
    recorded_by: str = ""
    option: str = ""
    history: tuple[Earlier, ...] = ()


@dataclass(frozen=True)
class Answer:
    """The option chosen, why, and when."""

    chosen: str
    rationale: str
    date: str


@dataclass(frozen=True)
class Rfc:
    """One RFC's header, read.

    ``path`` is its directory relative to the store, ``name`` that
    directory's own name.
    """

    id: str
    name: str
    path: str
    title: str = ""
    why: str = ""
    state: str = ""
    signals: tuple[str, ...] = ()
    tasks: tuple[str, ...] = ()
    blocks: tuple[str, ...] = ()
    related: tuple[str, ...] = ()
    options: tuple[Option, ...] = ()
    recommendation: str = ""
    reviewers: tuple[Reviewer, ...] = ()
    answer: Answer | None = None
    becomes_artifact: tuple[str, ...] = ()
    header: Mapping = field(default_factory=dict)
    has_body: bool = True

    @property
    def option_keys(self) -> tuple[str, ...]:
        return tuple(option.key for option in self.options)

    @property
    def blocked(self) -> tuple[str, ...]:
        """The tasks it blocks, each once, in the order first named."""
        return tuple(dict.fromkeys(self.blocks))


@dataclass(frozen=True)
class Unreadable:
    """An RFC whose header could not be read, and why.

    Carried rather than raised, so one broken file is a finding and the
    others are still checked. ``path`` is the header's, relative to the
    store; ``name`` its directory's.
    """

    path: str
    name: str
    reason: str


@dataclass(frozen=True)
class Records:
    """Every RFC directory in the store, read or not.

    ``names`` is every directory name, readable or not: an id claimed by
    two directories is a defect whether or not both headers parse.
    """

    rfcs: tuple[Rfc, ...] = ()
    unreadable: tuple[Unreadable, ...] = ()
    names: tuple[str, ...] = ()

    def named(self, name: str) -> Rfc | Unreadable | None:
        """What was read from the directory with this name."""
        found = [rfc for rfc in self.rfcs if rfc.name == name]
        found += [entry for entry in self.unreadable if entry.name == name]
        return found[0] if found else None


@dataclass(frozen=True)
class Vocabulary:
    """The words signals and perspectives are compared against.

    ``words`` holds a key only where the file declares it. A key absent,
    or the whole file, means those words are not compared — one fact,
    said once by the command, rather than a warning per RFC.
    """

    source: str
    present: bool
    words: Mapping[str, frozenset[str]] = field(default_factory=dict)

    def compares(self, key: str) -> bool:
        return key in self.words

    def knows(self, key: str, word: str) -> bool:
        return word in self.words.get(key, frozenset())


@dataclass(frozen=True)
class Finding:
    """One rule an RFC breaks, in the file that breaks it."""

    path: str
    severity: str
    message: str
