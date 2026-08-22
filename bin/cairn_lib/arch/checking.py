"""Is each registry still true, and is each trap still findable?

Ten groups of rule over sixteen slices, deterministic and in under a
second, so that a registry which has stopped describing the code cannot
reach a commit unnoticed:

```text
file       a meta.yml that will not read, a directory that is not a
           slice, an id that disagrees with its directory or that two
           directories claim, a slice with no prose page beside its
           meta.yml
fields     what a slice must carry, must not carry, and what an entry
           of may_depend_on or approved_exceptions has to say
owns       two slices claiming one path, and a child escaping its parent
coverage   a path under a root that no slice owns
ports      a via or an import naming nothing, or naming something the
           target slice does not own
children   a child depending on a slice its parent may not
docs       a doc path the working tree has not got
imports    an import crossing a boundary the registry does not permit
unused     an approved_exceptions entry no import matches, and a via or
           an edge no import goes through
traps      a trap: block that will not read, has no heading to name it,
           binds nothing that is there, or sits where nothing looks
           for it
```

**Traps ride along here rather than in a group of their own.** A trap is
an architecture record with `binds:` globs, this check already joins
globs against the files the working tree holds, and riding along puts
the format in the pre-commit hook before `D012` writes the first entry.

The vocabulary comes from `doc/architecture/slices/schema.yml` and
`doc/architecture/traps/schema.yml` rather than from constants here, so
adding a field to either does not need a code change to stop this
calling it unknown. What stays in code is the part a schema cannot
express: what containment means, which claim wins when two match, and
the joins against the files that are there.

**The two directions are not the same failure.** An import the registry
does not permit is drift and fails the commit. A port the code no longer
goes through is over-permission — a smell, worth printing and not worth
refusing a commit for — so it carries a severity and the exit code is
computed from the errors alone. The one exception is an
`approved_exceptions` entry no import matches: the record names
something that is not there, which is the same failure `ports` already
reports about a `via`, and deleting it is a pure win.

A finding is an answer, not a failure. Nothing here writes.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Iterator, Mapping, Sequence

from ..adr.globs import matches
from . import imports, ports
from .model import (
    Architecture,
    ApprovedException,
    Crossing,
    Dependency,
    Registry,
    Slice,
    Trap,
    TrapFormat,
)

# What a finding costs. An error is drift and refuses the commit; a
# notice is a smell, printed at the commit that caused it and refusing
# nothing.
ERROR = "error"
NOTICE = "notice"

# What a slice does about an import the rule refuses, said once and
# printed on every violation.
_FIX = "a may_depend_on via with a why, or an exception argued for"


@dataclass(frozen=True)
class Finding:
    """One rule broken, and the file that carries it."""

    path: str
    rule: str
    message: str
    severity: str = ERROR

    def __str__(self) -> str:
        if self.severity == ERROR:
            return f"{self.path}: {self.message}"
        return f"{self.path}: {self.severity}: {self.message}"


def errors(findings: Sequence[Finding]) -> tuple[Finding, ...]:
    """The findings that refuse a commit, out of everything reported."""
    return tuple(finding for finding in findings
                 if finding.severity == ERROR)


@dataclass(frozen=True)
class _Reach:
    """One slice's ports, joined against the imports it writes.

    The join both new rule groups read: ``forbidden`` is what no port
    covers, ``used`` is what some import went through, and
    ``resolvable`` is the ports worth asking the question about at all.
    """

    entry: Slice
    forbidden: tuple[Crossing, ...] = ()
    used: frozenset = frozenset()
    resolvable: tuple[ports.Port, ...] = ()

    def declared(self, target: str) -> tuple[ports.Port, ...]:
        """The ports of one edge that name something that exists."""
        return tuple(port for port in self.resolvable
                     if port.target == target)


def check(architecture: Architecture,
          present: Sequence[str] = ()) -> tuple[Finding, ...]:
    """Every rule the registries break, in file order.

    Args:
        architecture: the loaded registries, with the vocabulary they
            were read against.
        present: every path the working tree holds, repo-relative.
            The rules that join against the file system are skipped
            when it is empty, because "nothing matches" is what an
            empty list would say.

    Returns:
        One finding per broken rule. Empty means both registries
        describe what is there.
    """
    known = frozenset(str(path).replace("\\", "/") for path in present)
    findings = list(_unreadable(architecture))
    for entry in architecture.slices:
        findings.extend(_file_rules(entry, known))
        findings.extend(_field_rules(architecture, entry))
        findings.extend(_owns_rules(architecture, entry, known))
        findings.extend(_port_rules(architecture, entry, known))
        findings.extend(_child_rules(architecture, entry))
        findings.extend(_doc_rules(entry, known))
    findings.extend(_duplicate_rules(architecture))
    findings.extend(_coverage_rules(architecture, known))
    reach = _reach(architecture, known)
    findings.extend(_import_rules(architecture, reach))
    findings.extend(_unused_rules(architecture, reach))
    findings.extend(_trap_rules(architecture, known))
    return tuple(findings)


def _reach(architecture: Architecture,
           present: frozenset[str]) -> Mapping[tuple[str, str], _Reach]:
    """Every slice's declared ports, joined against the imports it writes.

    One join, two rules: the crossings no port covers are the `imports`
    findings, and the ports no crossing went through are the `unused`
    ones. Doing it once is also what keeps ``arch usage`` and this
    command from disagreeing about the same repository.
    """
    written: dict[tuple[str, str], list[Crossing]] = {}
    for crossing in imports.crossings(architecture, present):
        key = (crossing.registry, crossing.source)
        written.setdefault(key, []).append(crossing)
    return {entry.key: _slice_reach(architecture, entry,
                                    written.get(entry.key, ()), present)
            for entry in architecture.slices}


def _slice_reach(architecture: Architecture, entry: Slice,
                 crossings: Sequence[Crossing],
                 present: frozenset[str]) -> _Reach:
    surface = ports.surface(architecture, entry, present)
    forbidden: list[Crossing] = []
    used: set[ports.Port] = set()
    for crossing in crossings:
        covering = surface.covering(crossing)
        if not covering:
            forbidden.append(crossing)
            continue
        used.update(covering)
    return _Reach(entry=entry, forbidden=tuple(forbidden),
                  used=frozenset(used), resolvable=surface.resolvable)


def _import_rules(architecture: Architecture,
                  reach: Mapping[tuple[str, str], _Reach]
                  ) -> Iterator[Finding]:
    """An import crossing a boundary the registry does not permit.

    The finding sits on the line that writes it rather than on the
    `meta.yml` it disagrees with, because the import is the half that
    moved and the file is where the fix is made.
    """
    for entry in architecture.slices:
        for crossing in reach[entry.key].forbidden:
            yield Finding(crossing.location, "imports",
                          _forbidden(entry, crossing))


def _forbidden(entry: Slice, crossing: Crossing) -> str:
    """What is wrong, told apart by whether the edge exists at all."""
    if crossing.target not in entry.depends_on:
        return (f"imports {crossing.imported}, and '{crossing.source}' → "
                f"'{crossing.target}' is an edge the registry does not "
                f"declare; {_FIX}")
    return (f"imports {crossing.imported}, which no via of may_depend_on "
            f"'{crossing.target}' covers; {_FIX}")


def _unused_rules(architecture: Architecture,
                  reach: Mapping[tuple[str, str], _Reach]
                  ) -> Iterator[Finding]:
    """A rule the code no longer uses, in its two weights.

    A port naming nothing is skipped here: `ports` already reports it,
    and one broken line is not two findings. A `via` counts as gone
    through at one matching import — the port is a surface, and a slice
    reaching part of it has not drifted.
    """
    for entry in architecture.slices:
        yield from _unused_edges(entry, reach[entry.key])
        yield from _unused_exceptions(entry, reach[entry.key])


def _unused_edges(entry: Slice, reach: _Reach) -> Iterator[Finding]:
    for dependency in entry.may_depend_on:
        declared = reach.declared(dependency.slice_id)
        if not declared:
            continue
        unused = [port for port in declared if port not in reach.used]
        if len(unused) == len(declared):
            yield Finding(entry.path, "unused",
                          f"may_depend_on {dependency.slice_id}: no "
                          f"import goes through any of its via",
                          NOTICE)
            continue
        for port in unused:
            yield Finding(entry.path, "unused",
                          f"may_depend_on {dependency.slice_id}: via "
                          f"'{port.written}' is used by no import",
                          NOTICE)


def _unused_exceptions(entry: Slice, reach: _Reach) -> Iterator[Finding]:
    for exception in entry.approved_exceptions:
        port = ports.Port(None, exception.imported)
        if port not in reach.resolvable or port in reach.used:
            continue
        yield Finding(entry.path, "unused",
                      f"approved_exceptions: import "
                      f"'{exception.imported}' matches no import this "
                      f"slice writes; delete it")


def _duplicate_rules(architecture: Architecture) -> Iterator[Finding]:
    """One id, one slice — within a registry.

    Two directories of the same name at different depths would both load,
    and every lookup after that answers with whichever came first.
    """
    seen: dict[tuple[str, str], Slice] = {}
    for entry in architecture.slices:
        first = seen.get(entry.key)
        if first is None:
            seen[entry.key] = entry
            continue
        yield Finding(entry.path, "file",
                      f"id '{entry.id}' is already claimed by "
                      f"{first.path}")


def _unreadable(architecture: Architecture) -> Iterator[Finding]:
    for entry in architecture.unreadable:
        yield Finding(entry.path, "file", entry.reason)


def _file_rules(entry: Slice,
                present: frozenset[str]) -> Iterator[Finding]:
    """The id against its directory, and the page beside the fields."""
    directory = PurePosixPath(entry.directory).name
    if entry.id and entry.id != directory:
        yield Finding(entry.path, "file",
                      f"id '{entry.id}' sits in a directory called "
                      f"'{directory}'; a slice is named by both")
        return
    page = f"{entry.directory}/{entry.id}.md"
    if present and page not in present:
        yield Finding(entry.path, "file",
                      f"no {entry.id}.md beside meta.yml; a slice is a "
                      f"folder holding the fields and the page, so the "
                      f"two cannot drift apart")


def _field_rules(architecture: Architecture,
                 entry: Slice) -> Iterator[Finding]:
    vocabulary = architecture.vocabulary
    for name in vocabulary.required_fields:
        if name not in entry.fields:
            yield Finding(entry.path, "fields",
                          f"no {name}:, which every slice carries")
    known = frozenset(vocabulary.known_fields)
    for name in entry.fields:
        if name not in known:
            yield Finding(entry.path, "fields",
                          f"unknown field '{name}'; schema.yml declares "
                          f"no such field")
    for name, least in vocabulary.min_items.items():
        value = entry.fields.get(name)
        if isinstance(value, list) and len(value) < least:
            yield Finding(entry.path, "fields",
                          f"{name}: has {len(value)} entries; "
                          f"schema.yml asks for {least}")
    yield from _dependency_fields(architecture, entry)
    yield from _exception_fields(architecture, entry)


def _dependency_fields(architecture: Architecture,
                       entry: Slice) -> Iterator[Finding]:
    vocabulary = architecture.vocabulary
    seen: set[str] = set()
    for dependency in entry.may_depend_on:
        named = dependency.slice_id or "?"
        yield from _entry_fields(entry, "may_depend_on", named,
                                 dependency.fields,
                                 vocabulary.dependency_fields,
                                 vocabulary.required_dependency_fields)
        for name, least in vocabulary.dependency_min_items.items():
            value = dependency.fields.get(name)
            if isinstance(value, list) and len(value) < least:
                yield Finding(entry.path, "fields",
                              f"may_depend_on {named}: {name} has "
                              f"{len(value)} entries; schema.yml asks "
                              f"for {least}")
        yield from _dependency_target(architecture, entry, dependency)
        if dependency.slice_id in seen:
            yield Finding(entry.path, "fields",
                          f"may_depend_on names '{dependency.slice_id}' "
                          f"twice; one edge carries every port")
        seen.add(dependency.slice_id)


def _dependency_target(architecture: Architecture, entry: Slice,
                       dependency: Dependency) -> Iterator[Finding]:
    """The far end of an edge: a slice of this registry, not this one."""
    if not dependency.slice_id:
        return
    if dependency.slice_id == entry.id:
        yield Finding(entry.path, "fields",
                      "may_depend_on names this slice itself")
        return
    if architecture.slice(entry.registry, dependency.slice_id) is None:
        yield Finding(entry.path, "fields",
                      f"may_depend_on: '{dependency.slice_id}' is no "
                      f"slice of the {entry.registry} registry")


def _exception_fields(architecture: Architecture,
                      entry: Slice) -> Iterator[Finding]:
    vocabulary = architecture.vocabulary
    for exception in entry.approved_exceptions:
        named = exception.imported or "?"
        yield from _entry_fields(entry, "approved_exceptions", named,
                                 exception.fields,
                                 vocabulary.exception_fields,
                                 vocabulary.required_exception_fields)


def _entry_fields(entry: Slice, field: str, named: str, written,
                  declared: tuple[str, ...],
                  required: tuple[str, ...]) -> Iterator[Finding]:
    """One entry of a list field, against what the schema declares."""
    for name in required:
        # An empty list is the `min_items` rule's to report, so that one
        # missing port is not two findings.
        value = written.get(name)
        if value is None or (isinstance(value, str) and not value.strip()):
            yield Finding(entry.path, "fields",
                          f"{field} {named}: no {name}:, without which "
                          f"the record is invalid")
    for name in written:
        if name not in declared:
            yield Finding(entry.path, "fields",
                          f"{field} {named}: unknown field '{name}'")


def _owns_rules(architecture: Architecture, entry: Slice,
                present: frozenset[str]) -> Iterator[Finding]:
    """A child's claim has to lie inside its parent's."""
    if not present:
        return
    parent = architecture.parent(entry)
    if parent is None:
        return
    for path in sorted(present):
        if not entry.claims(path) or parent.claims(path):
            continue
        yield Finding(entry.path, "owns",
                      f"owns {path}, which its parent '{parent.id}' does "
                      f"not; a child narrows its parent and cannot reach "
                      f"outside it")


def _coverage_rules(architecture: Architecture,
                    present: frozenset[str]) -> Iterator[Finding]:
    """Every path under a root belongs to exactly one slice.

    Two slices matching one path is a conflict unless one of them is the
    other's ancestor: a child's claim narrows its parent's rather than
    colliding with it, and the deepest match owns the path.
    """
    if not present:
        return
    for registry in architecture.registries:
        for path in sorted(path for path in present
                           if registry.covers(path)):
            claimants = architecture.owning(path, registry.name)
            if not claimants:
                yield _unowned(registry, path)
                continue
            if len(claimants) > 1:
                named = ", ".join(sorted(one.id for one in claimants))
                yield Finding(claimants[0].path, "owns",
                              f"{path} is owned by {named}; a path "
                              f"belongs to exactly one slice")


def _unowned(registry: Registry, path: str) -> Finding:
    return Finding(path, "coverage",
                   f"no slice of the {registry.name} registry owns this "
                   f"path; add it to one slice's owns:")


def _port_rules(architecture: Architecture, entry: Slice,
                present: frozenset[str]) -> Iterator[Finding]:
    """A port that names nothing, or names another slice's file."""
    if not present:
        return
    for dependency in entry.may_depend_on:
        target = architecture.slice(entry.registry, dependency.slice_id)
        for port in dependency.via:
            yield from _port(architecture, entry, target, port,
                             f"may_depend_on {dependency.slice_id}: via",
                             present)
    for exception in entry.approved_exceptions:
        yield from _exception_port(architecture, entry, exception,
                                   present)


def _exception_port(architecture: Architecture, entry: Slice,
                    exception: ApprovedException,
                    present: frozenset[str]) -> Iterator[Finding]:
    yield from _port(architecture, entry, None, exception.imported,
                     "approved_exceptions: import", present)
    if exception.origin is None:
        return
    if not entry.claims(exception.origin):
        yield Finding(entry.path, "ports",
                      f"approved_exceptions: from "
                      f"'{exception.origin}' is not a path this slice "
                      f"owns")


def _port(architecture: Architecture, entry: Slice, target: Slice | None,
          port: str, label: str,
          present: frozenset[str]) -> Iterator[Finding]:
    """One `via` or `import`, resolved against what the repository holds.

    ``target`` is the slice the port is expected to sit in, where the
    edge names one. An exception names no slice, so its import is only
    asked to exist.
    """
    found = ports.resolve(architecture.root, target, port, present)
    if not found:
        yield Finding(entry.path, "ports",
                      f"{label}: '{port}' names nothing that exists")
        return
    if target is None:
        return
    outside = [path for path in found if not target.claims(path)]
    if outside:
        yield Finding(entry.path, "ports",
                      f"{label}: '{port}' names {outside[0]}, which "
                      f"'{target.id}' does not own")


def _child_rules(architecture: Architecture,
                 entry: Slice) -> Iterator[Finding]:
    """A child may not reach what its parent may not.

    Its parent is the one addition: a child sits inside it, so depending
    on it is depending on the slice it is part of.
    """
    parent = architecture.parent(entry)
    if parent is None:
        return
    allowed = {*parent.depends_on, parent.id}
    for target in entry.depends_on:
        if target and target not in allowed:
            yield Finding(entry.path, "children",
                          f"may_depend_on: '{target}', which its parent "
                          f"'{parent.id}' may not depend on")


def _doc_rules(entry: Slice,
               present: frozenset[str]) -> Iterator[Finding]:
    if not present:
        return
    for path in entry.doc:
        if path not in present:
            yield Finding(entry.path, "docs",
                          f"doc: '{path}' is not a file in the "
                          f"working tree")


def _trap_rules(architecture: Architecture,
                present: frozenset[str]) -> Iterator[Finding]:
    """Can this trap still be found, and does it still bind anything?

    A trap is prose plus one binding, so there is little to break — and
    each way of breaking it ends with the same failure: a fact somebody
    paid to learn that nothing shows the next reader.
    """
    trap_format = architecture.trap_format
    for trap in architecture.traps:
        if trap.reason is not None:
            yield Finding(trap.location, "traps", trap.reason)
            continue
        if not trap_format.covers(trap.path):
            yield Finding(trap.location, "traps", _misplaced(trap_format))
            continue
        if not trap.title:
            yield Finding(trap.location, "traps",
                          "no heading above the block; the heading is "
                          "the trap's title, and where a reader is sent")
        yield from _trap_fields(trap, trap_format)
        yield from _trap_binds(trap, present)


def _misplaced(trap_format: TrapFormat) -> str:
    roots = ", ".join(f"{root}/" for root in trap_format.roots)
    return (f"a trap: block here is surfaced by nothing; the scanned "
            f"roots are {roots}")


def _trap_fields(trap: Trap,
                 trap_format: TrapFormat) -> Iterator[Finding]:
    for name in trap_format.required_fields:
        if not trap.fields.get(name):
            yield Finding(trap.location, "traps",
                          f"no {name}:, without which the trap answers "
                          f"no question about a path")
    known = frozenset(trap_format.known_fields)
    for name in trap.fields:
        if name not in known:
            yield Finding(trap.location, "traps",
                          f"unknown field '{name}'; the trap format "
                          f"declares no such field")


def _trap_binds(trap: Trap,
                present: frozenset[str]) -> Iterator[Finding]:
    if not present:
        return
    for glob in trap.binds:
        if not any(matches(glob, path) for path in present):
            yield Finding(trap.location, "traps",
                          f"binds: '{glob}' matches no file in the "
                          f"working tree")
