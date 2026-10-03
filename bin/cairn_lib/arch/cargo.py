"""What a Cargo manifest depends on, resolved to the crates it names.

A Rust slice is a crate, and the link between two crates is written in
`Cargo.toml` rather than in a `use` line: rustc refuses a crate the
manifest does not name, so the manifest is the whole record of what a
crate may reach. This reads a manifest's dependency tables and says, for
each dependency on a crate the working tree holds, which file is that
crate's root — the file a Rust `via` names.

What is counted, optional or not:

```text
[dependencies]                         what the crate compiles against
[build-dependencies]                   what its build script runs
[target.'<cfg>'.dependencies]          either of those, for one target
[target.'<cfg>'.build-dependencies]
```

What it deliberately does not read:

```text
dev-dependencies   plain or per target. A test constructs the
                   collaborators of what it exercises, which is why the
                   test roots are exempt from may_depend_on, and a
                   dev-dependency is the same thing declared here
a .rs file         no `use` line is opened. A crate the manifest does
                   not name does not compile, so a `use` could only add
                   an unused dependency, which rustc's own lint is for
a version, git or  names nothing this repository holds
registry
dependency
what Cargo would   a manifest that will not parse, `workspace = true`
refuse             with no workspace root to resolve it, a path with no
                   manifest or crate root behind it: no dependency, the
                   way an unresolvable Dart import is no crossing. The
                   edge it carried shows as unused
```

What counts as a dependency always comes from `tomllib`. The text is
read only to say which line names one, because `tomllib` keeps no
positions and a finding is fixed where it is written.

Nothing here writes, and a manifest the working tree does not list is
never read.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from posixpath import dirname, join, normpath
from typing import Iterator, Mapping

MANIFEST = "Cargo.toml"

# The tables a dependency is counted from, at the top level and under
# each `[target.'<cfg>']`. `dev-dependencies` is left out on purpose.
_COUNTED = ("dependencies", "build-dependencies")
_TARGET = "target"

# Where a crate's root is when its `[lib] path` does not say.
_LIB = "lib"
_DEFAULT_ROOT = "src/lib.rs"

# The two ways a dependency names a crate in this repository.
_PATH = "path"
_WORKSPACE = "workspace"

# Where a header or a key line is read as TOML on its own.
_HEADER = "["
_COMMENT = "#"
_ASSIGN = "="

# The line a dependency is reported at when no line names it, which only
# a table written inline in its parent's line can cause.
_FIRST_LINE = 1


@dataclass(frozen=True)
class CrateDependency:
    """One dependency a manifest writes on a crate this tree holds.

    ``written`` is the dependency's key as the manifest writes it, so a
    finding names what somebody typed; ``crate_root`` is the depended-on
    crate's root file, repo-relative, which is what a `via` matches.
    """

    written: str
    line: int
    crate_root: str


@dataclass(frozen=True)
class _Manifest:
    """One `Cargo.toml`, as text and as the tables `tomllib` reads."""

    path: str
    text: str
    fields: Mapping

    @property
    def directory(self) -> str:
        return dirname(self.path)


@dataclass(frozen=True)
class _Tree:
    """What resolving a dependency may read: the files git listed."""

    root: Path
    present: frozenset[str]

    def manifest(self, path: str) -> _Manifest | None:
        """A listed manifest, or ``None`` when it cannot be read as one.

        Not listed, gone since the listing, not UTF-8, or not TOML are
        all the same answer: Cargo would refuse the tree, and that is
        Cargo's to report rather than this scan's.
        """
        if path not in self.present:
            return None
        try:
            text = (self.root / path).read_text(encoding="utf-8")
            return _Manifest(path, text, tomllib.loads(text))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
            return None


def dependencies(root: Path, manifest: str,
                 present: frozenset[str]) -> tuple[CrateDependency, ...]:
    """Every counted dependency of one manifest on a crate this tree holds.

    Args:
        root: the repository root every path is relative to, resolved
            as the configuration holds it: Cargo holds a member's path
            resolved, and an absolute `exclude` entry is compared with
            the path under this root as written.
        manifest: the `Cargo.toml` to read, repo-relative.
        present: every path the working tree holds, repo-relative. A
            workspace root, a depended-on manifest and a crate root
            count only when listed, which is also what keeps the
            workspace search inside the repository.

    Returns:
        One per dependency and counted table, in line order. A
        dependency written in two counted tables is two, the way two
        import lines are.
    """
    tree = _Tree(root, present)
    member = tree.manifest(manifest)
    if member is None:
        return ()
    found = list(_resolved(tree, member))
    return tuple(sorted(found, key=lambda one: one.line))


def _resolved(tree: _Tree, member: _Manifest) -> Iterator[CrateDependency]:
    lines = _key_lines(member.text)
    for table, entries in _counted_tables(member.fields):
        for written, spec in entries.items():
            directory = _crate_directory(tree, member, written, spec)
            crate_root = _crate_root(tree, directory) if directory else None
            if crate_root is None:
                continue
            yield CrateDependency(written=written,
                                  line=_line(lines, table, written),
                                  crate_root=crate_root)


def _counted_tables(fields: Mapping
                    ) -> Iterator[tuple[tuple[str, ...], Mapping]]:
    """Each counted table, with the key path that names it."""
    for name in _COUNTED:
        yield (name,), _table(fields, name)
    for platform, tables in _table(fields, _TARGET).items():
        for name in _COUNTED:
            yield (_TARGET, platform, name), _table(tables, name)


def _crate_directory(tree: _Tree, member: _Manifest, written: str,
                     spec: object) -> str | None:
    """The directory a dependency names, or ``None`` for any other kind.

    A bare string is a version, and a table with neither `path` nor
    `workspace = true` is a registry or a git dependency.
    """
    if not isinstance(spec, dict):
        return None
    path = spec.get(_PATH)
    if isinstance(path, str):
        return _at(member.directory, path)
    if spec.get(_WORKSPACE) is True:
        return _inherited(tree, member, written)
    return None


def _inherited(tree: _Tree, member: _Manifest, written: str) -> str | None:
    """A `workspace = true` dependency, through its workspace root.

    The root's `[workspace.dependencies]` entry is relative to the root,
    not to the member, and the root may lie outside every source root.
    """
    workspace = _workspace_root(tree, member)
    if workspace is None:
        return None
    declared = _table(_table(workspace.fields, _WORKSPACE), "dependencies")
    spec = declared.get(written)
    if not isinstance(spec, dict) or not isinstance(spec.get(_PATH), str):
        return None
    return _at(workspace.directory, spec[_PATH])


def _workspace_root(tree: _Tree, member: _Manifest) -> _Manifest | None:
    """Cargo's own rule: `package.workspace`, else the nearest ancestor.

    `package.workspace` names the root, and no `exclude` is consulted.
    Otherwise the root is the nearest manifest at or above the member's
    directory, the member's own included, that declares `[workspace]`
    and does not exclude the member; one that does is passed over and
    the search goes on upwards. Only listed manifests count, and the
    search ends at the repository root.
    """
    declared = _table(member.fields, "package").get(_WORKSPACE)
    if isinstance(declared, str):
        return _declaring(tree, _at(member.directory, declared))
    for directory in _ancestors(member.directory):
        found = _declaring(tree, directory)
        if found is not None and not _excludes(tree, found, member):
            return found
    return None


def _declaring(tree: _Tree, directory: str) -> _Manifest | None:
    """The listed manifest in a directory, when it declares `[workspace]`."""
    found = tree.manifest(_at(directory, MANIFEST))
    return found if found is not None and _WORKSPACE in found.fields else None


def _excludes(tree: _Tree, workspace: _Manifest, member: _Manifest) -> bool:
    """Whether a workspace keeps a member out of it.

    Cargo's `is_excluded`: the member is excluded when an `exclude`
    entry covers its manifest and no `members` entry does. What is
    tested is the path of the member's `Cargo.toml` file, not its
    directory, so `exclude = ["x/Cargo.toml"]` excludes crate `x`.
    """
    config = _table(workspace.fields, _WORKSPACE)
    root = _absolute(tree, workspace.directory)
    manifest = _absolute(tree, member.path)
    return (_covers(root, config.get("exclude"), manifest)
            and not _covers(root, config.get("members"), manifest))


def _covers(root: PurePosixPath, entries: object,
            manifest: PurePosixPath) -> bool:
    """Whether an entry joined to the root is the manifest or above it.

    Cargo's `manifest_path.starts_with(root.join(entry))`, compared
    component by component and with nothing normalised but what a path
    component drops: a `.` and a trailing `/` are not components, while
    `..` stays as written, so `x/../x` is not above `x/Cargo.toml`. An
    absolute entry stands for itself. A glob is not expanded:
    `members = ["crates/*"]` does not bring back a crate
    `exclude = ["crates/x"]` keeps out, and `crates/x` does not cover
    `crates/xy`.
    """
    if not isinstance(entries, list):
        return False
    return any(isinstance(entry, str)
               and manifest.is_relative_to(root / entry)
               for entry in entries)


def _absolute(tree: _Tree, path: str) -> PurePosixPath:
    """A repo-relative path as Cargo holds it: under the resolved root."""
    return PurePosixPath(tree.root, path)


def _ancestors(directory: str) -> Iterator[str]:
    """A directory and every one above it, up to the repository root."""
    start = PurePosixPath(directory)
    for each in (start, *start.parents):
        yield each.as_posix()


def _crate_root(tree: _Tree, directory: str) -> str | None:
    """The crate's root file: its `[lib] path`, else `src/lib.rs`."""
    crate = tree.manifest(_at(directory, MANIFEST))
    if crate is None:
        return None
    written = _table(crate.fields, _LIB).get(_PATH)
    root = _at(directory, written if isinstance(written, str)
               else _DEFAULT_ROOT)
    return root if root in tree.present else None


def _at(directory: str, path: str) -> str:
    """A path relative to a directory, repo-relative and normalised."""
    return normpath(join(directory, path))


def _table(fields: object, key: str) -> Mapping:
    """A sub-table, or an empty one when it is missing or not a table."""
    if not isinstance(fields, dict):
        return {}
    found = fields.get(key)
    return found if isinstance(found, dict) else {}


def _line(lines: Mapping[tuple[tuple[str, ...], str], int],
          table: tuple[str, ...], written: str) -> int:
    """The line naming a dependency in one table.

    Failing that, the line naming the table, then its parent's: a table
    written inline on its parent's line is all that leaves a dependency
    with no line of its own.
    """
    path = (*table, written)
    for depth in range(len(path), 0, -1):
        found = lines.get((path[:depth - 1], path[depth - 1]))
        if found is not None:
            return found
    return _FIRST_LINE


def _key_lines(text: str) -> dict[tuple[tuple[str, ...], str], int]:
    """The first line naming each key, under the table it sits in.

    Keyed by (the table's key path, the key), so `crypto` under
    `[dependencies]` and under `[dev-dependencies]` are two lines. A
    header and a key are each handed to `tomllib` on their own, so
    quoting and dotted keys are TOML's to read and not this module's.

    Each line is read alone, so three things put the line wrong, and
    only the line, never what counts:

    ```text
    a line of a multi-line array that reads    taken for a header, and
    as a header on its own (`  ["x"]`)          the keys after it filed
    a line of a multi-line string that reads    under that table
    as a header or a key (`[dependencies]`)
    a quoted key holding `=` (`"a=b" = ...`)   cut at that `=`, so it
                                                names nothing, and the
                                                table's line stands in
    ```
    """
    found: dict[tuple[tuple[str, ...], str], int] = {}
    table: tuple[str, ...] = ()
    for number, line in enumerate(text.splitlines(), 1):
        header = _header(line)
        if header is not None:
            table, start, path = header, 0, header
        else:
            start, path = len(table), (*table, *_key(line))
        for depth in range(start, len(path)):
            found.setdefault((path[:depth], path[depth]), number)
    return found


def _header(line: str) -> tuple[str, ...] | None:
    """The key path a table header opens, or ``None`` for any other line."""
    stripped = line.strip()
    if not stripped.startswith(_HEADER):
        return None
    try:
        return _chain(tomllib.loads(stripped))
    except tomllib.TOMLDecodeError:
        return None


def _key(line: str) -> tuple[str, ...]:
    """The dotted key a line assigns to, or nothing when it assigns none.

    Only the part before the first `=` is read, so a value spread over
    several lines does not stop its first line being found.
    """
    name, assigns, _ = line.strip().partition(_ASSIGN)
    if not assigns or name.startswith(_COMMENT):
        return ()
    try:
        return _chain(tomllib.loads(f"{name}{_ASSIGN} 0"))
    except tomllib.TOMLDecodeError:
        return ()


def _chain(parsed: object) -> tuple[str, ...]:
    """The keys down a one-line document's single branch.

    A `[[bin]]` header reads as a list holding one table, so a list is
    stepped into rather than ended at.
    """
    keys: list[str] = []
    node = parsed
    while True:
        if isinstance(node, list) and node:
            node = node[-1]
        elif isinstance(node, dict) and len(node) == 1:
            key, node = next(iter(node.items()))
            keys.append(key)
        else:
            return tuple(keys)
