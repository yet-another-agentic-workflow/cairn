"""Every import that leaves the slice it was written in.

The scan the registries are checked against. `may_depend_on` is a rule
about imports, and until something reads the imports that actually exist
it is a rule only a reviewer enforces — which is the knowledge that does
not survive being delegated.

One scanner, three readers: `checking.py` turns a crossing the registry
does not permit into a finding, the same pass reports the ports no
crossing used, and `arch usage` counts them. A second scan is how two
answers about one repository start to disagree.

**Language follows the file name**, not a registry field. `.dart` takes
the Dart rules and `.kt` the Kotlin ones, so a third component in either
language is one `registries:` block in the schema and no code change
here. Rust is read from its manifests rather than its source: a file
called `Cargo.toml` is one crossing per dependency on another slice's
crate, written at the manifest's line and reaching that crate's root
file. `cargo.py` says which dependencies count and why.

What it deliberately does not see:

```text
ignored files     the generated tree is ignored and rebuilt, so an
                  import into frontend/lib/_gen/** resolves to nothing
                  and is not a crossing. No source file writes one. The
                  mechanism is git's own --exclude-standard, in
                  repository.py, and not a path list kept here
a reference in    only a line beginning `import` is read. The KDoc in
prose             account/KeyMaterial.kt names ...sync.Snapshot, and
                  anchoring is what stops that becoming an invented edge
a call with no    sync writes accounts.last_seq in plain SQL. No import
import           records it, which is why it is on the slice's page
a `use` line      no `.rs` file is opened. A crate the manifest does not
                  name does not compile, so the manifest is the record
```

Nothing here writes, and a file is opened only to read its imports.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from posixpath import normpath
from typing import Collection, Iterator, Mapping

from . import cargo, ports
from .errors import ArchError
from .loading import read_yaml_mapping
from .model import Architecture, Crossing, Registry, Slice

# Both anchored at the start of a line, which is the whole defence
# against a fully qualified name in a comment being read as an edge.
_DART_IMPORT = re.compile(r"^import\s+'([^']+)'")
_KOTLIN_IMPORT = re.compile(r"^import\s+([\w.*]+)")

# The file extensions this knows how to read, and the language each one
# is. A file under a source root with any other suffix carries no import
# — `application.yml`, a migration, an asset, a `.rs` file — and is not
# opened, unless it is a Cargo manifest, which is read by its name.
_DART = ".dart"
_KOTLIN = ".kt"

# What a Dart import writes for something outside this package: the SDK,
# and a dependency. Neither is a file this repository holds.
_SDK_PREFIX = "dart:"
_PACKAGE_PREFIX = "package:"

# How a Dart package is recognised, so that `package:keepclone/x` can be
# resolved without the prefix being written down anywhere: a source root
# called `lib` with a pubspec beside it is a package, and the pubspec
# says what it is called.
_PACKAGE_ROOT = "lib"
_PUBSPEC = "pubspec.yaml"
_PUBSPEC_NAME = "name"

# The last segment of a Kotlin import that names a whole package rather
# than one class. It is legal Kotlin and this repository writes none;
# reading it as the package is what keeps that from being a silent miss.
_ALL = "*"


@dataclass(frozen=True)
class _Scan:
    """What reading one registry's source needs, gathered once.

    ``present`` is the whole working tree and ``sources`` this
    registry's share of it. Only a manifest needs the first: a Cargo
    workspace root may lie outside every source root.
    """

    root: Path
    architecture: Architecture
    registry: Registry
    present: frozenset[str]
    sources: frozenset[str]
    prefixes: Mapping[str, str]


def crossings(architecture: Architecture,
              present: Collection[str] = ()) -> tuple[Crossing, ...]:
    """Every import that leaves the slice the importing file belongs to.

    Args:
        architecture: the loaded registries, which say where each
            component's source is and which slice owns each file.
        present: every path the working tree holds, repo-relative.
            Empty means nothing is read, the same way the rules in
            ``check`` that join against the file system say nothing
            without it.

    Returns:
        One crossing per import, in file order then line order. An
        import inside its own slice, into an ignored file, or into a
        package this repository does not hold is not one.
    """
    known = frozenset(present)
    if not known:
        return ()
    found: list[Crossing] = []
    for registry in architecture.registries:
        found.extend(_registry_crossings(architecture, registry, known))
    return tuple(found)


def _registry_crossings(architecture: Architecture, registry: Registry,
                        present: frozenset[str]) -> Iterator[Crossing]:
    """One component's source, read file by file.

    The source roots only. `may_depend_on` governs them and not the test
    roots, and the schema says why.
    """
    scan = _Scan(root=architecture.root, architecture=architecture,
                 registry=registry, present=present,
                 sources=_source_files(registry, present),
                 prefixes=_package_prefixes(architecture.root, registry))
    for path in sorted(scan.sources):
        source = _owner(scan, path)
        if source is None:
            continue
        yield from _file_crossings(scan, path, source)


def _source_files(registry: Registry,
                  present: frozenset[str]) -> frozenset[str]:
    """Every present path under this registry's source roots."""
    return frozenset(path for path in present
                     if any(path.startswith(f"{root}/")
                            for root in registry.source_roots))


def _file_crossings(scan: _Scan, path: str,
                    source: Slice) -> Iterator[Crossing]:
    """One file's imports, read by the rules of its language."""
    file = PurePosixPath(path)
    if file.suffix == _DART:
        yield from _dart_crossings(scan, path, source)
    elif file.suffix == _KOTLIN:
        yield from _kotlin_crossings(scan, path, source)
    elif file.name == cargo.MANIFEST:
        yield from _cargo_crossings(scan, path, source)


def _dart_crossings(scan: _Scan, path: str,
                    source: Slice) -> Iterator[Crossing]:
    directory = PurePosixPath(path).parent.as_posix()
    for line, written in _statements(scan.root / path, _DART_IMPORT):
        imported = _dart_target(scan, directory, written)
        if imported is None:
            continue
        yield from _crossing(scan, path, line, source, written, imported)


def _dart_target(scan: _Scan, directory: str, written: str) -> str | None:
    """The file a Dart import names, or ``None``.

    ``dart:`` is the SDK and ``package:`` anything but this package is a
    dependency; neither is a file this repository holds. Everything else
    is relative to the importing file's own directory, which is what the
    language does.
    """
    if written.startswith(_SDK_PREFIX):
        return None
    for prefix, root in scan.prefixes.items():
        if written.startswith(prefix):
            return _in_sources(scan, f"{root}{written[len(prefix):]}")
    if written.startswith(_PACKAGE_PREFIX):
        return None
    return _in_sources(scan, normpath(f"{directory}/{written}"))


def _in_sources(scan: _Scan, path: str) -> str | None:
    """The path, if the repository holds it under this registry."""
    return path if path in scan.sources else None


def _kotlin_crossings(scan: _Scan, path: str,
                      source: Slice) -> Iterator[Crossing]:
    for line, written in _statements(scan.root / path, _KOTLIN_IMPORT):
        for imported in ports.resolve(scan.root, None, _port(written),
                                      scan.sources):
            yield from _crossing(scan, path, line, source, written,
                                 imported)


def _cargo_crossings(scan: _Scan, path: str,
                     source: Slice) -> Iterator[Crossing]:
    """A manifest's dependencies, each reaching its crate's root file.

    The crate root is what a Rust `via` names, so a Cargo crossing is
    covered, excepted and counted by the same join as an import. A root
    outside this registry's sources is not one, as a Dart import into a
    test root is not.
    """
    for dependency in cargo.dependencies(scan.root, path, scan.present):
        imported = _in_sources(scan, dependency.crate_root)
        if imported is None:
            continue
        yield from _crossing(scan, path, dependency.line, source,
                             dependency.written, imported)


def _port(written: str) -> str:
    """A Kotlin import as a port the resolver understands.

    A name is a class and resolves as one. A wildcard names the package
    instead, so it becomes the path glob that package spells — the one
    place the two port forms meet, and the reason a wildcard import is
    read rather than skipped.
    """
    package, _, name = written.rpartition(".")
    if name != _ALL or not package:
        return written
    return f"**/{package.replace('.', '/')}/*"


def _crossing(scan: _Scan, path: str, line: int, source: Slice,
              written: str, imported: str) -> Iterator[Crossing]:
    """One resolved import, if it leaves the slice that wrote it."""
    target = _owner(scan, imported)
    if target is None or target.id == source.id:
        return
    yield Crossing(path=path, line=line, registry=scan.registry.name,
                   source=source.id, target=target.id, written=written,
                   imported=imported)


def _owner(scan: _Scan, path: str) -> Slice | None:
    """The one slice owning a file, or ``None`` when the answer is not one.

    Nothing owning it is a `coverage` finding and two slices owning it an
    `owns` finding. Either way the import cannot be attributed, and
    saying so a second time here would add nothing to what is already
    reported about the same file.
    """
    found = scan.architecture.owning(path, scan.registry.name)
    return found[0] if len(found) == 1 else None


def _statements(path: Path,
                pattern: re.Pattern) -> Iterator[tuple[int, str]]:
    """Every import a file writes, with the line it is written on.

    A file that will not open yields nothing rather than raising: the
    list is what git said the tree held, and a checkout landing between
    the listing and the read is not this scan's to report.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return
    for number, line in enumerate(text.splitlines(), 1):
        found = pattern.match(line)
        if found:
            yield number, found.group(1)


def _package_prefixes(root: Path,
                      registry: Registry) -> dict[str, str]:
    """``package:<name>/`` to the source root it stands for.

    Derived rather than declared: a source root called `lib` with a
    `pubspec.yaml` beside it is a Dart package, and the pubspec says what
    an import inside it writes. A root with no pubspec beside it is not
    guessed at — it contributes nothing, and a `package:` import into it
    resolves to nothing rather than to an invented path.
    """
    found: dict[str, str] = {}
    for source_root in registry.source_roots:
        directory = PurePosixPath(source_root)
        if directory.name != _PACKAGE_ROOT:
            continue
        name = _package_name(root / directory.parent / _PUBSPEC)
        if name:
            found[f"{_PACKAGE_PREFIX}{name}/"] = f"{source_root}/"
    return found


def _package_name(pubspec: Path) -> str:
    """What a pubspec calls its package, or "" when there is none."""
    try:
        parsed = read_yaml_mapping(pubspec)
    except ArchError:
        return ""
    return str(parsed.get(_PUBSPEC_NAME, "")).strip()
