# cairn arch

One query over the slice registries — `frontend/doc/slices/` and
`backend/doc/slices/` — against the schema they share,
[`doc/architecture/slices/schema.yml`](../../doc/architecture/slices/schema.yml),
and over the traps in the documentation against
[`doc/architecture/traps/schema.yml`](../../doc/architecture/traps/schema.yml).
The group writes nothing. Installation and the shape of the tool are in
[`../README.md`](../README.md); the overview above this reference is
[the toolbox](../../doc/toolbox.md).

| Command            | Answers                                          |
| ------------------ | ------------------------------------------------ |
| `cairn arch check` | "Do the registries and the traps still describe the code?" |

```sh
bin/cairn arch --help
```

No command takes a registry directory. The registries are this
repository's, the check joins them against what git tracks here, and the
conventions being enforced are this repository's own — the same reason
`cairn adr` has no corpus argument.

## arch check

```sh
bin/cairn arch check
bin/cairn arch check --json
```

Eight groups of rule over sixteen slices and every trap, one finding per
line, each naming the file that carries it:

```text
frontend/doc/slices/notes/meta.yml: may_depend_on sync: via 'frontend/lib/sync/ports/**' names nothing that exists
frontend/lib/notes/presentation/search/search_field.dart: no slice of the frontend registry owns this path; add it to one slice's owns:
```

| Group      | Reports                                                   |
| ---------- | --------------------------------------------------------- |
| `file`     | a `meta.yml` that will not parse, a directory in a registry that is not a slice, an id that disagrees with its directory, a slice with no prose page beside its fields |
| `fields`   | a required field missing, a field the schema does not declare, a list shorter than the schema asks for, an entry of `may_depend_on` or `approved_exceptions` missing a required key or carrying an unknown one, an edge naming an unknown slice, this slice itself, or the same slice twice |
| `owns`     | two slices claiming one path, and a child claiming a path outside its parent |
| `coverage` | a tracked path under a declared root that no slice owns    |
| `ports`    | a `via` or an `import` naming nothing that exists, a `via` naming a path the target slice does not own, a `from` that is not a path the slice owns |
| `children` | a child depending on a slice its parent may not            |
| `docs`     | a `doc` path that is not tracked                           |
| `traps`    | a `trap:` block that will not parse, has no heading above it, carries no `binds` or an undeclared key, binds a glob matching no tracked file, or sits in a markdown file outside the scanned roots |

Nothing found prints `no findings` and exits `0`. Anything found prints
the findings on stdout and one summary line on stderr, and exits `2` — a
finding is an answer, not a failure, and a script has to be able to tell
it from "the registries could not be read".

### What it does not do

**It reads no imports.** Comparing `may_depend_on` against the imports
that actually exist is `F070`, together with the decision about what to
do with the violations that already exist. Adding the scan here would
remove that task's reason to exist and its decision with it.

**It does not govern the test roots.** Both roots are owned — every
tracked file belongs to exactly one slice — and the dependency rule
covers the source roots only. The schema says why.

### How a port is resolved

A `via` entry is a path glob or a fully qualified class, and which one it
is follows from the value: a `/` makes it a path.

```text
frontend/lib/sync/domain/**                    a glob, matched as binds: is
com.keepclone.backend.auth.DeviceDirectory     a class, resolved below
```

A glob is matched against tracked paths with the same segment-aware
matcher `adr for` uses, so `*` never crosses a `/` and `**` stands for
any number of segments ([`adr.md`](adr.md#how-a-glob-is-matched)).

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
against tracked files, and riding along puts the format in the
pre-commit hook before `D012` writes the first entry.

One rule is worth naming. **A `trap:` block outside the scanned roots is
a finding, not a silent miss** — a trap nothing surfaces is the failure
the whole format exists to prevent. So every tracked markdown file is
read, not only the ones under the roots. The two exclusions the schema
declares, task directories and design notes, are carved out of the
question entirely: a block in either is neither a trap nor a finding,
because both are working documents where the format is routinely quoted.

Fences nest by length, so a three-backtick block inside a four-backtick
fence is quoted rather than declared. Without that, every page
explaining the format would register a trap nobody wrote.

Over today's corpus this group reports nothing, because no trap has been
written in the format yet. That is `D012`.

### The hook

`.githooks/pre-commit` runs `task check`, then `adr check`, then this, so
a registry that has stopped describing the code cannot reach a commit
unnoticed. Turning the hook on is once per clone and is
`bin/cairn task check --install-hook`; all three checks come with it.

The rule that bites most often is `coverage`: a new file in a directory
no slice claims fails the commit that adds it. That is the point — the
alternative is a registry that is quietly a subset of the code — and the
fix is one line in one `meta.yml`.

## Structure

```text
bin/cairn_lib/arch/
├── model.py      Slice, Dependency, ApprovedException, Registry,
│                 Vocabulary, Trap, TrapFormat, Architecture
├── loading.py    both schemas -> the registries, their slices, the traps
├── traps.py      the markdown walk: fences, headings, and the binding
├── checking.py   the rules, each naming the file and what is wrong
├── errors.py     ArchError, so the top level reports it like any group
└── cli.py        add_group(), the handler, and both renderings
```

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

## Tests

```sh
python3 -m unittest discover -s bin/tests
```

`test_arch.py` writes fixtures into a temporary registry carrying both
of this repository's real schemas, with one substitution: the
`registries:` block, which names directories that only exist here. Every
rule is therefore checked against the vocabulary that ships.

Its backstops run over this repository — the check finds nothing, every
declared root holds tracked files, every slice carries both halves,
every trap binds a path this repository tracks, and the
approved-exception count is asserted at two. That last one is a
ratchet rather than a fact: raising it means editing a test, which is
where a decision to tolerate one more reach-through should have to be
made.
