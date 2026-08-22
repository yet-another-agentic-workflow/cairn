"""What a port names, resolved against what the repository holds.

A `via`, an `approved_exceptions` import and an import statement are the
same value written in three places, so the resolution lives here rather
than in the rule that first needed it: `checking.py` asks whether a
declared port still names something, `imports.py` asks which file an
import statement reaches, and `arch usage` counts how often each port is
gone through. Three readers, one answer — two resolvers would disagree
in exactly the cases nobody notices.

A port is a path glob or a fully qualified class, and which one it is
follows from the value: a `/` makes it a path. The class half is
load-bearing on the server, where Kotlin lets a file hold more than one
class and a port is therefore not resolvable by file name alone.

Nothing here writes. A file is opened only to see what it declares.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterator, Mapping

from ..adr.globs import matches
from .model import Architecture, Crossing, Slice

# What a fully qualified class is declared as, in either language. A port
# written as a class rather than a path is resolved against the files its
# target slice owns, and this is how the declaration is recognised when
# the file is not named after it — `RegistrationPolicy` lives in
# `RegistrationProperties.kt`, and Kotlin allows that.
_DECLARATION = ("class", "object", "interface", "enum class",
                "annotation class", "typealias", "fun", "val", "const val")

# A port naming a path always carries a separator; one naming a class
# never does. That is the whole test, and it is why a `via` cannot be a
# bare file name.
_PATH_MARKER = "/"


@dataclass(frozen=True)
class Port:
    """One port a slice declares, and what it was declared for.

    ``target`` is the slice an edge reaches. An approved exception names
    no slice — it is an import the rule refuses and the slice writes
    anyway — so it carries ``None``, which is also what tells the two
    apart wherever both are counted.
    """

    target: str | None
    written: str

    @property
    def is_exception(self) -> bool:
        """Was this written as an exception rather than as a `via`?"""
        return self.target is None


@dataclass(frozen=True)
class Surface:
    """Everything one slice may reach, resolved to the files it names.

    Built once per slice because the same port is asked about once per
    import: resolving a glob is a scan of every present path, and every
    question after that is a membership test.
    """

    entry: Slice
    named: Mapping[Port, frozenset[str]]

    def covering(self, crossing: Crossing) -> tuple[Port, ...]:
        """Every port of this slice that permits one crossing.

        More than one is possible, because two globs may overlap, and
        each of them counts as gone through: a port the code does use is
        not over-permission whatever else covers the same import.
        """
        found = [port for port in self._edge_ports(crossing.target)
                 if crossing.imported in self.named.get(port, ())]
        found.extend(port for port in self._exception_ports(crossing.path)
                     if crossing.imported in self.named.get(port, ()))
        return tuple(found)

    @property
    def resolvable(self) -> tuple[Port, ...]:
        """The ports that name something, in the order they were written.

        A port naming nothing is already a `ports` finding, and asking
        whether an import goes through it would report the same broken
        line twice. Declaration order, because a finding printed in the
        order a mapping happened to hash is a diff nobody can read.
        """
        return tuple(port for port, paths in self.named.items() if paths)

    def _edge_ports(self, target: str) -> Iterator[Port]:
        """The ports of the edge reaching one slice, if there is one."""
        for dependency in self.entry.may_depend_on:
            if dependency.slice_id != target:
                continue
            for written in dependency.via:
                yield Port(target, written)

    def _exception_ports(self, path: str) -> Iterator[Port]:
        """The exceptions covering imports written in one file.

        ``from`` narrows an exception to the file that writes the
        import; without it the exception covers the whole slice.
        """
        for exception in self.entry.approved_exceptions:
            if exception.origin and not matches(exception.origin, path):
                continue
            yield Port(None, exception.imported)


def surface(architecture: Architecture, entry: Slice,
            present: frozenset[str]) -> Surface:
    """Resolve every port one slice declares, once.

    Args:
        architecture: the loaded registries; the root is what a class
            port is read against.
        entry: the slice whose `may_depend_on` and
            `approved_exceptions` are being resolved.
        present: every path the working tree holds, repo-relative.

    Returns:
        The slice's ports, each mapped to the files it names. A port
        naming nothing maps to the empty set rather than being dropped,
        because "names nothing" is an answer two rules need.
    """
    named: dict[Port, frozenset[str]] = {}
    for dependency in entry.may_depend_on:
        target = architecture.slice(entry.registry, dependency.slice_id)
        for written in dependency.via:
            named[Port(dependency.slice_id, written)] = frozenset(
                resolve(architecture.root, target, written, present))
    for exception in entry.approved_exceptions:
        named[Port(None, exception.imported)] = frozenset(
            resolve(architecture.root, None, exception.imported, present))
    return Surface(entry=entry, named=named)


def resolve(root: Path, target: Slice | None, port: str,
            present: frozenset[str]) -> list[str]:
    """The present paths a port names, as a path glob or as a class.

    Args:
        root: the repository root, which a class port is read against.
        target: the slice the port is expected to sit in, where one is
            known. ``None`` widens the search to every present file,
            which is what an exception and an import statement need.
        port: the value as it was written.
        present: every path the working tree holds, repo-relative.

    Returns:
        The paths it names, in path order. Empty means it names nothing
        that exists.
    """
    if _PATH_MARKER in port:
        return sorted(path for path in present if matches(port, path))
    return _class_files(root, target, port, present)


def _class_files(root: Path, target: Slice | None, port: str,
                 present: frozenset[str]) -> list[str]:
    """The file declaring a fully qualified class, if one does.

    The package is a path fragment, so the candidates are the files under
    it; the class is either the file's own name or a declaration inside
    one of them, because Kotlin lets a file hold more than one class.
    """
    package, _, name = port.rpartition(".")
    if not package or not name:
        return []
    fragment = f"/{package.replace('.', '/')}/"
    candidates = [path for path in sorted(present)
                  if fragment in f"/{path}"
                  and (target is None or target.claims(path))]
    named = [path for path in candidates
             if PurePosixPath(path).stem == name]
    if named:
        return named
    return [path for path in candidates
            if _declares(root / path, name)]


def _declares(path: Path, name: str) -> bool:
    """Does this file declare something called ``name``?"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    pattern = "|".join(_DECLARATION)
    return re.search(rf"\b(?:{pattern})\s+{re.escape(name)}\b",
                     text) is not None
