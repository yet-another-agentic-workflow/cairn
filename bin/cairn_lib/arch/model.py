"""The slice registries as data. Everything here is read-only and frozen.

A slice's `meta.yml` is the data; the page beside it is the slice. Only
the first is modelled — the prose is read by people, and nothing here
opens it.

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
    """Every registry, and every slice below them."""

    root: Path
    registries: tuple[Registry, ...] = ()
    slices: tuple[Slice, ...] = ()
    vocabulary: Vocabulary = field(default_factory=Vocabulary)
    unreadable: tuple[Unreadable, ...] = ()

    def registry(self, name: str) -> Registry | None:
        for entry in self.registries:
            if entry.name == name:
                return entry
        return None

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
