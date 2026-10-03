# cairn arch

One query over the slice registries — the ones the project's slice
schema declares under `registries:`, which is `architecture.slices` in
`.cairn/cairn.yml` and
[`doc/architecture/slices/schema.yml`](../../doc/architecture/slices/schema.yml)
unless it says otherwise — against that schema, and over the traps in the documentation against
[`doc/architecture/traps/schema.yml`](../../doc/architecture/traps/schema.yml).
The group writes nothing. Installation and the shape of the tool are in
[`../../README.md`](../../README.md); the overview above this reference is
[the toolbox](../toolbox.md).

| Command            | Answers                                          |
| ------------------ | ------------------------------------------------ |
| `cairn arch check` | "Do the registries and the traps still describe the code?" |
| `cairn arch usage` | "How heavily is each permitted port actually used?" |

```sh
bin/cairn arch --help
```

No command takes a registry directory. The registries are this
repository's, the check joins them against the files this working tree
holds, and the conventions being enforced are this repository's own —
the same reason `cairn adr` has no corpus argument.

## arch check

```sh
bin/cairn arch check
bin/cairn arch check --json
```

Ten groups of rule over sixteen slices, every import under the source
roots and every trap, one finding per line, each naming the file that
carries it:

```text
frontend/doc/slices/notes/meta.yml: may_depend_on sync: via 'frontend/lib/sync/ports/**' names nothing that exists
frontend/lib/notes/presentation/search/search_field.dart: no slice of the frontend registry owns this path; add it to one slice's owns:
frontend/lib/notes/domain/label_service.dart:5: imports frontend/lib/sync/domain/record_gateway.dart, which no via of may_depend_on 'sync' covers; a may_depend_on via with a why, or an exception argued for
```

| Group      | Reports                                                   |
| ---------- | --------------------------------------------------------- |
| `file`     | a `meta.yml` that will not parse, a directory in a registry that is not a slice, an id that disagrees with its directory, a slice with no prose page beside its fields |
| `fields`   | a required field missing, a field the schema does not declare, a list shorter than the schema asks for, an entry of `may_depend_on` or `approved_exceptions` missing a required key or carrying an unknown one, an edge naming an unknown slice, this slice itself, or the same slice twice |
| `owns`     | two slices claiming one path, and a child claiming a path outside its parent |
| `coverage` | a path under a declared root that no slice owns            |
| `ports`    | a `via` or an `import` naming nothing that exists, a `via` naming a path the target slice does not own, a `from` that is not a path the slice owns |
| `children` | a child depending on a slice its parent may not            |
| `docs`     | a `doc` path the working tree has not got                  |
| `imports`  | an import or a Cargo dependency under a source root crossing a boundary `may_depend_on` does not permit and no `approved_exception` covers |
| `unused`   | an `approved_exceptions` entry no import matches (error), and a `via` or an edge no import goes through (notice) |
| `traps`    | a `trap:` block that will not parse, has no heading above it, carries no `binds` or an undeclared key, binds a glob matching no file in the working tree, or sits in a markdown file outside the scanned roots |

Nothing found prints `no findings` and exits `0`. Anything found prints
the findings on stdout and one summary line on stderr, and exits `2` — a
finding is an answer, not a failure, and a script has to be able to tell
it from "the registries could not be read".

### The two weights

Not everything found is worth refusing a commit for, so a finding
carries a severity and **the exit code is computed from the errors
alone**:

```text
error    an import the registry does not permit, and an
         approved_exceptions entry no import matches. Both are a record
         and the code disagreeing; the second names something that is
         not there, and deleting it is a pure win
notice   a via or an edge no import goes through. Over-permission is a
         smell, not a defect: it prints at the commit that caused it,
         marked `notice:` in the line, and refuses nothing
```

A `via` counts as used at **one** matching import, not at all of them —
the port is a surface, and a slice reaching part of it has not drifted.
An edge is used when any of its `via`s is, so "unused edge" is the case
where all of them are; the two rules nest and one finding is emitted, on
the edge. A port that names nothing is left to the `ports` group, so one
broken line is never two findings.

### What the import scan reads

Every `.dart` file under `frontend/lib`, every `.kt` file under
`backend/src/main` and every `Cargo.toml` under a Rust component's
source roots that the working tree holds, in whichever slice owns it.
Language follows the file name rather than a registry field, so a third
component in any of these languages is one `registries:` block in the
schema and no code change.

```text
dart    a line beginning `import '…'`. Relative against the importing
        file's own directory; `package:<this package>/` against the
        source root, with the prefix derived from the `pubspec.yaml`
        beside a root called `lib`. `dart:` and every other package is
        a dependency and not a crossing
kotlin  a line beginning `import …`, resolved the way a `via` written
        as a class is. A wildcard names its package rather than a class
cargo   a `Cargo.toml`, read with `tomllib`. Each `path` or
        `workspace = true` dependency in `[dependencies]`,
        `[build-dependencies]` or either under `[target.'<cfg>']`,
        optional or not, reaches the depended-on crate's root file: its
        `[lib] path`, else `src/lib.rs`. `workspace = true` resolves
        through the workspace root — `package.workspace`, else the
        nearest listed ancestor `Cargo.toml` declaring a `[workspace]`
        that does not exclude the crate, since Cargo passes over one
        that does — which may lie outside every source root. A version,
        `git` or registry dependency names nothing here.
        Excluded is Cargo's `is_excluded`: some `exclude` entry, joined
        to the workspace's directory, is the crate's `Cargo.toml` or a
        directory above it, and no `members` entry is. The path tested
        is the manifest file's, so `x/Cargo.toml` excludes `x`. It is
        compared component by component: a `.` or a trailing `/` counts
        for nothing, a `..` stays as written (`x/../x` does not name
        `x`), an absolute entry stands for itself against the resolved
        repository, and a glob is not expanded
```

An import inside its own slice is not a crossing and is not recorded:
`may_depend_on` says nothing about it.

**A Cargo crossing sits at the manifest's line and reaches the crate
root.** `tomllib` keeps no positions, so the line is found in the text,
under the table the dependency was counted from; what counts as a
dependency never is. A crate written in two counted tables is two
crossings, as two import lines are. Because the crossing reaches the
crate root, a Rust `via` names that file or a glob covering it
(`core/crates/keepclone-crypto/src/lib.rs`,
`core/crates/keepclone-crypto/**`), and an `approved_exceptions` entry
naming the root with `from:` the manifest covers it. The crate is the
grain: a `via` naming any other file of a crate is gone through by
nothing.

### What it still cannot see

**A crossing with no import statement.** `sync` writes
`accounts.last_seq` in plain SQL, under the account's advisory lock. No
field can hold it and no scan can find it, which is why it is written on
the slice's own page.

**A fully qualified name in prose.** Both patterns are anchored at the
start of a line. The KDoc in `account/KeyMaterial.kt` names
`…sync.Snapshot` and the one in `server/ApiVersionFilter.kt` names
`…auth.DeviceTokenAuthFilter`; without the anchor each would become an
edge nobody wrote.

**An ignored file.** The generated tree is ignored and rebuilt, so an
import into `frontend/lib/_gen/**` would resolve to nothing. No source
file writes one — codegen here is `part`, not `import`. What carries
that is git's own `--exclude-standard`, not a path list in the scanner:
a file written this session is read, and an ignored one never is.

**The test roots.** Both roots are owned — every file under either
belongs to exactly one slice — and the dependency rule covers the
source roots only. The schema says why.

**A dev-dependency.** Neither `[dev-dependencies]` nor its per-target
form is read, for the reason the test roots are exempt: a test
constructs the collaborators of what it exercises.

**A `use` line.** No `.rs` file is opened. rustc refuses a crate the
manifest does not name, so a `use` could add only a dependency declared
and never referenced — which rustc's `unused_crate_dependencies` lint
is for — or a port finer than a crate, which would need the module tree
resolved.

**A manifest Cargo would refuse.** One that will not parse, a
`workspace = true` with no workspace root to resolve it, a path with no
manifest or crate root behind it: none contributes a crossing, and the
scan of every other file goes on. The trace is the edge it carried,
reported as unused.

### Why it started clean

The check was turned on over a repository with no violations, which was
measured rather than assumed: 197 cross-slice imports under
`frontend/lib` and 13 under `backend/src/main`, and none of them outside
what the registries already permit beyond the two recorded
`approved_exceptions`. So there is no baseline file and none is wanted —
`approved_exceptions` already records exactly this, per import, with a
reason and the condition that would end it, and it is a drift number
that only shrinks.

### How a port is resolved

A `via` entry is a path glob or a fully qualified class, and which one it
is follows from the value: a `/` makes it a path.

```text
frontend/lib/sync/domain/**                    a glob, matched as binds: is
com.keepclone.backend.auth.DeviceDirectory     a class, resolved below
```

A glob is matched against the paths that are there with the same
segment-aware matcher `adr for` uses, so `*` never crosses a `/` and
`**` stands for any number of segments
([`adr.md`](adr.md#how-a-glob-is-matched)).

A class is resolved against the files its target slice owns: the package
becomes a path fragment, and the class is either a file named after it or
a declaration inside one of the files under that package. The second half
is load-bearing on the server, where Kotlin lets a file hold more than
one class — `RegistrationPolicy` lives in `RegistrationProperties.kt`.

### Why the traps are checked here

A trap is a heading, a fenced `yaml` block carrying `binds:`, and the
prose below it, written in the document its subject already has —
[`doc/architecture/traps/schema.yml`](../../doc/architecture/traps/schema.yml)
is the format, and [`context`](context.md#how-a-trap-is-matched) is what
reads it. It gets no group of its own for three reasons: it is an
architecture record with `binds` globs, this check already joins globs
against the files that are there, and riding along puts the format in
the pre-commit hook with everything else the registry is checked for.

One rule is worth naming. **A `trap:` block outside the scanned roots is
a finding, not a silent miss** — a trap nothing surfaces is the failure
the whole format exists to prevent. So every markdown file the working
tree holds is read, not only the ones under the roots. The two
exclusions the schema declares, task directories and design notes, are
carved out of the question entirely: a block in either is neither a
trap nor a finding, because both are working documents where the
format is routinely quoted.

Fences nest by length, so a three-backtick block inside a four-backtick
fence is quoted rather than declared. Without that, every page
explaining the format would register a trap nobody wrote.

Over today's corpus this group reports nothing: every trap parses, is
headed, sits under a scanned root, and binds a path that is still
there.

### The hook

`.githooks/pre-commit` runs `task check`, then `adr check`, then this, so
a registry that has stopped describing the code cannot reach a commit
unnoticed. Turning the hook on is once per clone and is
`bin/roady task check --install-hook`; all three checks come with it.

The rule that bites most often is `coverage`: a new file in a directory
no slice claims fails the commit that adds it. That is the point — the
alternative is a registry that is quietly a subset of the code — and the
fix is one line in one `meta.yml`.

## arch usage

```sh
bin/cairn arch usage
bin/cairn arch usage --json
```

Every declared port, and the imports that go through it: one line per
edge, one per `via`, and under each `via` the files that write it. The
answer ends in a summary — thirty-four edges, fifty-five `via`s, and how
many imports the two carry.

```text
frontend
  notes → sync                                                  33
    frontend/lib/sync/domain/**                                 25
      frontend/lib/notes/domain/label_service.dart
      frontend/lib/notes/domain/note_service.dart
      …
    frontend/lib/sync/presentation/**                            5
      frontend/lib/notes/presentation/notes_list/notes_list_screen.dart
      …
    frontend/lib/sync/sync_module.dart                           3
      frontend/lib/notes/notes_module.dart
      …
```

**A count is not a finding**, which is why this is a row of its own
rather than a flag on `check`. It reports and never judges: the exit
code is always `0`, and a port at `0` is marked `unused` in the line
rather than refused.

The question it answers is what a boundary would cost. "May `notes` stop
reaching `sync`?" is unanswerable from the registry, which says only
that it may; the count says whether ending it is one line or thirty. An
edge's own count is its distinct imports rather than the sum of its
ports', because two globs may overlap and one import through both is
still one import.

It reads the same scan `check` does. An import an `approved_exception`
covers goes through no port and so is counted by neither — `check` is
what reports on those.

## Structure

```text
bin/cairn_lib/arch/
├── model.py      Slice, Dependency, ApprovedException, Registry,
│                 Crossing, Vocabulary, Trap, TrapFormat, Architecture
├── loading.py    both schemas -> the registries, their slices, the traps
├── traps.py      the markdown walk: fences, headings, and the binding
├── ports.py      what a via, an exception and an import statement name
├── imports.py    the scan: every import that leaves its own slice
├── cargo.py      what a Cargo.toml depends on, resolved to crate roots
├── checking.py   the rules, each naming the file and what is wrong
├── errors.py     ArchError, so the top level reports it like any group
└── cli.py        add_group(), both handlers, and every rendering
```

**One scanner, three readers.** `imports.py` produces the crossings;
`checking.py` turns the ones no port covers into findings and the ports
no crossing used into notices, and `arch usage` counts the same join. A
second scan is how two answers about one repository start to disagree.

**One port resolver.** A `via`, an `approved_exceptions` import and an
import statement are the same value written in three places, so
`ports.py` resolves all three. Two resolvers would drift in exactly the
cases that are hard to notice — which is the reason this group already
reuses `adr/globs.py` rather than carrying a second matcher.

`Architecture.owning(path)` and `.overlapping(query)` are the two
ownership questions, on the model rather than in `checking.py`, because
`cairn context` asks the same two. The first answers about one file with
the deepest claim winning; the second about everything at or below a
directory.

It reuses `adr/globs.py` rather than carrying a second matcher: `owns`,
`binds` and `via` are the same kind of glob, and two matchers would drift
in exactly the cases that are hard to notice.

**Slice ids are unique within a registry, not across them.** The client
and the server both have an `auth` and a `sync`. So a slice is addressed
by the pair, and `may_depend_on` resolves inside one registry.

**Parenthood is directory nesting.** A slice directory inside another
slice directory is its child, and the two rules that follow — a child's
`owns` lies inside its parent's, a child may not reach what its parent
may not — are checked from that alone. Nothing populates a second level
today, so the fixtures are what exercise it.

A `meta.yml` that cannot be read does not stop the load. It is carried
as an `Unreadable` beside the slices, so `check` reports it and the rest
of the registry is still checked.

## Exit codes

| Code | Meaning                                                    |
| ---- | ---------------------------------------------------------- |
| `0`  | the command succeeded                                       |
| `1`  | the registries could not be read                            |
| `2`  | `check` found something                                     |

The launcher's own failures are not answers: a `2` that uv returns
comes with a stderr line beginning `error:`, which cairn prints only
with `1`, and `env` exits `127` when uv is not on the PATH. Nor is a
usage mistake, which also exits `2`, after a `usage:` line
([the README](../../README.md#exit-codes)).

## Tests

```sh
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
```

`test_arch.py` writes fixtures into a temporary registry carrying both
of this repository's real schemas, with one substitution: the
`registries:` block, which names directories that only exist here. Every
rule is therefore checked against the vocabulary that ships.

Its backstops run over this repository — the check finds nothing and
raises no notice, the scan reads the imports that are there, every
declared root holds files, every slice carries both halves, every
declared port names something, every trap binds a path that is there,
and the approved-exception count is asserted at two.
That last one is a ratchet rather than a fact: raising it means editing
a test, which is where a decision to tolerate one more reach-through
should have to be made.
