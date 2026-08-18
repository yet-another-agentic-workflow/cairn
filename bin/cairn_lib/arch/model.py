"""The slice registries as data. Everything here is read-only and frozen.

A slice's `meta.yml` is the data; the page beside it is the slice. Only
the first is modelled — the prose is read by people, and nothing here
opens it. A trap is the one record here whose prose *is* the record, and
even there only its binding is data.

Slice ids are unique **within a registry** and not across them: the
client and the server both have an ``auth`` and a ``sync``, and they are
different slices of different components. So a slice is addressed by the
pair, and ``may_depend_on`` resolves inside one registry.

The whole parsed mapping travels beside the named fields, the same way a
record's frontmatter does, so that a field added to the schema reaches
``check`` without this model learning about it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Mapping

from ..adr.globs import matches, overlaps


@dataclass(frozen=True)
class Dependency:
    """One entry of ``may_depend_on``: which slice, through what, why."""

    slice_id: str
    via: tuple[str, ...]
    why: str
    fields: Mapping = field(default_factory=dict, compare=False,
                            repr=False)


@dataclass(frozen=True)
class ApprovedException:
    """One import the rule refuses and this slice writes anyway.

    ``origin`` is the schema's ``from``, which is optional: without it the
    exception covers the whole slice rather than one file.
    """

    imported: str
    why: str
    origin: str | None = None
    fields: Mapping = field(default_factory=dict, compare=False,
                            repr=False)


@dataclass(frozen=True)
class Slice:
    """One slice directory, as its ``meta.yml`` was written."""

    id: str
    title: str
    owns: tuple[str, ...] = ()
    may_depend_on: tuple[Dependency, ...] = ()
    approved_exceptions: tuple[ApprovedException, ...] = ()
    doc: tuple[str, ...] = ()
    registry: str = ""
    parent_id: str | None = None
    path: str = ""
    fields: Mapping = field(default_factory=dict, compare=False,
                            repr=False)

    @property
    def key(self) -> tuple[str, str]:
        """What addresses this slice: its registry, then its id."""
        return (self.registry, self.id)

    @property
    def directory(self) -> str:
        """The slice's own directory, which its id has to name."""
        return PurePosixPath(self.path).parent.as_posix()

    @property
    def depends_on(self) -> tuple[str, ...]:
        """The slice ids this one declares an edge to, in order."""
        return tuple(entry.slice_id for entry in self.may_depend_on)

    def claims(self, path: str) -> bool:
        """Does one of this slice's ``owns`` globs cover this exact file?

        Args:
            path: one file path, repo-relative. It does not have to
                exist: ``owns`` says where a slice's files go, not only
                where they are.
        """
        return any(matches(glob, path) for glob in self.owns)

    def could_claim(self, query: str) -> bool:
        """Could this slice own something at or below this query?

        The wider question, for a directory or a path deeper than any
        glob names. ``claims`` answers about one file; this answers
        about everything a query could reach.
        """
        return any(overlaps(glob, query) for glob in self.owns)


@dataclass(frozen=True)
class Crossing:
    """One import that leaves the slice the file belongs to.

    ``written`` is the import statement's own text — a relative path on
    the client, a fully qualified class on the server — and ``imported``
    is the tracked file it resolves to. Both are carried because a
    finding has to name what somebody wrote, while a rule matches what
    it meant.

    An import inside one slice is not a crossing and is not recorded:
    `may_depend_on` says nothing about it, and the scan would otherwise
    carry six hundred rows nothing asks a question of.
    """

    path: str
    line: int
    registry: str
    source: str
    target: str
    written: str
    imported: str

    @property
    def location(self) -> str:
        """The file and the line it is written on, for a finding."""
        return f"{self.path}:{self.line}"


@dataclass(frozen=True)
class Registry:
    """One component's registry: where it is, and what it has to cover.

    The two kinds of root differ in one thing. Both are owned — every
    tracked path under either belongs to exactly one slice — and
    ``may_depend_on`` governs the source roots only. The schema says why.
    """

    name: str
    directory: str
    source_roots: tuple[str, ...] = ()
    test_roots: tuple[str, ...] = ()

    @property
    def roots(self) -> tuple[str, ...]:
        """Everything this registry has to account for."""
        return (*self.source_roots, *self.test_roots)

    def covers(self, path: str) -> bool:
        """Does this registry have to account for this path?"""
        return any(path == root or path.startswith(f"{root}/")
                   for root in self.roots)


@dataclass(frozen=True)
class Trap:
    """One ``trap:`` block, and the heading it was written under.

    A trap is prose with a binding: the block carries ``binds``, the
    heading names it, and the paragraphs below it are the trap itself.
    Only the binding is data — nothing here reads the body except to
    hand it back.

    ``reason`` is what the block could not be read as. It is carried on
    the trap rather than raised, for the reason :class:`Unreadable`
    exists: ``check`` reports it, and ``context`` skips it instead of
    losing the answer it was asked for.
    """

    path: str
    line: int
    title: str = ""
    anchor: str = ""
    binds: tuple[str, ...] = ()
    body: str = ""
    fields: Mapping = field(default_factory=dict, compare=False,
                            repr=False)
    reason: str | None = None

    @property
    def location(self) -> str:
        """The file and the line the block starts on, for a finding."""
        return f"{self.path}:{self.line}"

    @property
    def link(self) -> str:
        """Where a reader is sent: the page, at the heading."""
        if not self.anchor:
            return self.path
        return f"{self.path}#{self.anchor}"

    def binding_globs(self, query: str) -> tuple[str, ...]:
        """The ``binds`` entries that could cover this path.

        Args:
            query: a file or a directory, repo-relative. It does not
                have to exist, exactly as a record's ``binds`` query
                does not.

        Returns:
            The globs that overlap the query, in the order the block
            wrote them. Empty means this trap is not about that path.
        """
        return tuple(glob for glob in self.binds
                     if overlaps(glob, query))


@dataclass(frozen=True)
class TrapFormat:
    """What ``doc/architecture/traps/schema.yml`` declares, as data.

    The roots and the exclusions are here rather than in code for the
    reason the slice :class:`Vocabulary` is: the schema is the one place
    the format is written down, and a root added there must not need an
    edit here to be read.
    """

    roots: tuple[str, ...] = ()
    exclusions: tuple[str, ...] = ()
    required_fields: tuple[str, ...] = ()
    optional_fields: tuple[str, ...] = ()

    @property
    def known_fields(self) -> tuple[str, ...]:
        """Every key a ``trap:`` block may carry, in declaration order."""
        return (*self.required_fields, *self.optional_fields)

    def excludes(self, path: str) -> bool:
        """Is this a file where the format is quoted rather than used?

        A block there is neither a trap nor a finding, which is why this
        is asked before anything else.
        """
        return any(matches(glob, path) for glob in self.exclusions)

    def covers(self, path: str) -> bool:
        """Is this a file a trap may live in?

        A block outside these roots is read all the same, and reported
        as misplaced: a trap nothing surfaces is the failure the format
        exists to prevent.
        """
        return any(path == root or path.startswith(f"{root}/")
                   for root in self.roots)


@dataclass(frozen=True)
class Unreadable:
    """A file in a registry that could not be read as a slice.

    Carried beside the slices rather than raised, so ``check`` reports it
    and the rest of the registry can still be checked — a load that
    refused would have nothing to say about the one file that broke it.
    """

    path: str
    reason: str


@dataclass(frozen=True)
class Vocabulary:
    """What ``schema.yml`` declares, as data.

    ``check`` compares slices against this rather than against a copy of
    the schema in code, so a field added there does not need an edit here
    to stop being called unknown.
    """

    required_fields: tuple[str, ...] = ()
    optional_fields: tuple[str, ...] = ()
    min_items: Mapping[str, int] = field(default_factory=dict)
    dependency_fields: tuple[str, ...] = ()
    required_dependency_fields: tuple[str, ...] = ()
    dependency_min_items: Mapping[str, int] = field(default_factory=dict)
    exception_fields: tuple[str, ...] = ()
    required_exception_fields: tuple[str, ...] = ()

    @property
    def known_fields(self) -> tuple[str, ...]:
        """Every field a slice may carry, in declaration order."""
        return (*self.required_fields, *self.optional_fields)


@dataclass(frozen=True)
class Architecture:
    """Every registry, every slice below them, and every trap."""

    root: Path
    registries: tuple[Registry, ...] = ()
    slices: tuple[Slice, ...] = ()
    vocabulary: Vocabulary = field(default_factory=Vocabulary)
    unreadable: tuple[Unreadable, ...] = ()
    traps: tuple[Trap, ...] = ()
    trap_format: TrapFormat = field(default_factory=TrapFormat)

    def registry(self, name: str) -> Registry | None:
        for entry in self.registries:
            if entry.name == name:
                return entry
        return None

    def covering(self, path: str) -> Registry | None:
        """The registry that has to account for this path, if one does.

        A path under no registry's roots — anything in ``doc/``, or a
        path that exists nowhere — answers ``None``, which is an answer
        rather than an absence.
        """
        for entry in self.registries:
            if entry.covers(path):
                return entry
        return None

    def owning(self, path: str,
               registry: str | None = None) -> tuple[Slice, ...]:
        """The slices owning this exact file, deepest claim first.

        A child's claim narrows its parent's rather than colliding with
        it, so a path inside a child answers with the child alone. More
        than one slice left is the conflict ``check`` reports.

        Args:
            path: one file path, repo-relative; it does not have to
                exist.
            registry: the registry to ask, or ``None`` for both.
        """
        return self._deepest([entry for entry in self._within(registry)
                              if entry.claims(path)])

    def overlapping(self, query: str,
                    registry: str | None = None) -> tuple[Slice, ...]:
        """Every slice that could own something at or below this query.

        The query for a directory, and for the file that does not exist
        yet. It over-returns rather than miss one, which is the
        direction ``adr for`` already chose.

        Args:
            query: a file or a directory, repo-relative.
            registry: the registry to ask, or ``None`` for both.
        """
        return tuple(entry for entry in self._within(registry)
                     if entry.could_claim(query))

    def within(self, registry: str) -> tuple[Slice, ...]:
        """Every slice of one registry, in file order."""
        return tuple(entry for entry in self.slices
                     if entry.registry == registry)

    def slice(self, registry: str, slice_id: str) -> Slice | None:
        """One slice by the pair that addresses it, or ``None``."""
        for entry in self.slices:
            if entry.registry == registry and entry.id == slice_id:
                return entry
        return None

    def parent(self, entry: Slice) -> Slice | None:
        """The slice this one sits inside, or ``None`` at the top."""
        if entry.parent_id is None:
            return None
        return self.slice(entry.registry, entry.parent_id)

    def ancestors(self, entry: Slice) -> tuple[Slice, ...]:
        """Every slice this one sits inside, nearest first.

        A cycle cannot happen — parenthood is directory nesting — but the
        walk is bounded anyway, because a loader bug should report a
        finding rather than hang.
        """
        found: list[Slice] = []
        current = self.parent(entry)
        while current is not None and current not in found:
            found.append(current)
            current = self.parent(current)
        return tuple(found)

    def _within(self, registry: str | None) -> tuple[Slice, ...]:
        """Every slice of one registry, or of both."""
        if registry is None:
            return self.slices
        return self.within(registry)

    def _deepest(self, owners: list[Slice]) -> tuple[Slice, ...]:
        """Drop every owner that another owner sits inside."""
        ancestors = {ancestor.key
                     for entry in owners
                     for ancestor in self.ancestors(entry)}
        return tuple(entry for entry in owners
                     if entry.key not in ancestors)
