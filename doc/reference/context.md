# cairn context

One query for everything that governs a path: the slice it belongs to
and what that slice may reach, the decisions and principles that bind
it, the traps aimed at it, and the unfinished tasks already in it.
Installation and the shape of the tool are in
[`../../README.md`](../../README.md); the overview above this reference is
[the toolbox](../toolbox.md).

| Command                  | Answers                                  |
| ------------------------ | ---------------------------------------- |
| `cairn context <path>...` | "What governs this path?"               |

```sh
bin/cairn context --help
```

**It is the one bare verb in the tree.** Every other command sits under
the noun that owns the data it reads; this one has four nouns as inputs
and none of them as its subject — the subject is the path. Filing it
under any one group would hide it from the other three, and nobody looks
under `arch` for which tasks touch a file. [`../../README.md`](../../README.md#the-command-tree-convention)
argues that and sets the boundary a second exception would have to pass.

**It owns no data.** No loader, no format, no cache, no `--output`.
It calls the four loaders and renders; anything it needed that a group
could answer was lifted into that group instead, which is why
`Corpus.binding` and `Architecture.owning` exist. `adr` and `arch` can
be trusted because nothing in them writes, and this inherits the
property by joining them.

## context

```sh
bin/cairn context frontend/lib/notes/presentation/notes_list.dart
bin/cairn context frontend/lib doc/security.md
bin/cairn context backend/src/main/kotlin/com/keepclone/backend/sync --json
```

One block per queried path:

```text
frontend/lib/notes/presentation/notes_list.dart

slice      frontend/notes  Notes, documents, labels, the editor, the list and
                           the trash
may reach  core      frontend/lib/core/**
           database  frontend/lib/database/app_database.dart
           auth      frontend/lib/auth/presentation/**
           settings  frontend/lib/settings/domain/**, +1
           sync      frontend/lib/sync/domain/**, +2
exceptions 1  frontend/lib/settings/data/device_preferences.dart
              from frontend/lib/notes/presentation/trash/trash_cubit.dart
binds      ADR-0013  system  accepted  Deletion converges through trashed
                                       state; purge is a separate act
           ADR-0022  client  accepted  Every feature is a module that wires
                                       itself
traps      none bind this path
tasks      F055  backlog  Persist the notes order in the account settings
read next  frontend/doc/slices/notes/notes.md
           frontend/doc/architecture/notes-list.md
```

| Section      | Where it comes from                                    |
| ------------ | ------------------------------------------------------ |
| `slice`      | `frontend/doc/slices/` and `backend/doc/slices/`, as `<registry>/<id>` |
| `may reach`  | that slice's `may_depend_on`: the slice reached, and the port |
| `exceptions` | its `approved_exceptions`: how many, what, and from where |
| `binds`      | `doc/adr/` and `doc/principles/` — the same answer `adr for` gives |
| `traps`      | the `trap:` blocks in the documentation whose `binds` cover the path |
| `tasks`      | the unfinished tasks whose description or plan names the path |
| `read next`  | the slice's `doc:` pages, then the traps' headings      |

**The query does not have to exist.** Asking about a file you are about
to write is the main case, and it is why every match is a glob question
rather than a directory listing.

**One thing is elided, and it is counted.** A port list prints its first
glob and `, +2` for the rest; `--json` carries them all. Nothing else is
dropped, ranked or truncated — a filter that quietly lost one would be
the failure this command exists to prevent
([P001](../../doc/principles/P001-tool-narrows-agent-argues.md)).

### Three answers that are answers

```text
slice      none — no slice of the frontend registry owns this path
slice      outside every registry — no registry root covers this path
traps      none bind this path
```

The first is a coverage finding for `arch check` and only a report here.
The second is ordinary: `doc/` is not a component root, and the records
and traps below it still print. Every section prints its own "none", so
nothing matching at all is readable rather than blank.

### How a slice is matched

Two questions, in that order. First: which slice *owns* this exact file,
where a child's claim narrows its parent's and the deepest match wins.
If none does — the query names a directory, or a path deeper than any
glob describes — then: which slices could own something at or below it.
That is why `context frontend/lib` answers with every slice of the
client rather than with nothing.

`may reach` is the registry's rule and **not a check of the imports that
exist**. Nothing here has read a single import statement:
[`arch check`](arch.md#arch-check) is what compares the two, and
[`arch usage`](arch.md#arch-usage) what says how heavily each port is
gone through.

### How a record is matched

The same segment-aware matcher `adr for` uses, over the same corpus:
`*` never crosses a `/`, `**` stands for any number of segments, and a
query naming a directory over-returns rather than miss one
([`adr.md`](adr.md#how-a-glob-is-matched)). `binds` here and
`bin/cairn adr for <path>` cannot disagree, because there is one filter
and both call it.

### How a trap is matched

A trap is a heading, a fenced `yaml` block carrying `binds:`, and the
prose below it, written in the document its subject already has. The
format is [`doc/architecture/traps/schema.yml`](../../doc/architecture/traps/schema.yml),
and `arch check` is what keeps it honest — a block that will not parse,
binds nothing that is there, or sits where nothing looks for it is a
finding there.

````text
### AppBar applies surfaceTint at elevation 3

```yaml
trap:
  binds:
    - frontend/lib/core/theme/**
```

A shared colour role is not a shared colour: Material tints the bar and
not the body behind it.
````

The four-backtick fence above is not decoration: fences nest by length,
so a three-backtick block inside it is quoted rather than declared. It
is what lets this page show the format without registering a trap nobody
wrote.

The heading is the title and the anchor `read next` sends you to; the
prose is the trap. Nothing is inlined here — the point of this command
is to be the first thing read, not the only one.

**A path with no trap aimed at it answers `none bind this path`**, and
that is the ordinary answer rather than a defect. Traps are written
where their subject is already documented — the architecture pages, one
claim per heading — so most files are governed by a slice and a decision
and by no trap at all.

### How a task is matched, and who matches it

**cairn does not hold the tasks.** The `tasks` section is roady's
answer, obtained by running one command:

```sh
roady task touching <path>... --json --roadmap <store>
```

`.cairn/cairn.yml` names the provider and the store; every queried path
goes in one call, because the store is read once however many are asked
about. What the scan does is
[`roady task touching`](../../roady/doc/reference/task.md#task-touching)'s to describe: it reads
what each unfinished task *says*, and it over-returns rather than
missing a collision.

**A missing provider costs this section and nothing else.** If roady is
not installed, exits non-zero or prints something unreadable, the other
four sections are printed and a warning goes to stderr. A tool that died
because an optional neighbour was absent would be worse than one that
says which section is missing and why.

### `--json`

The same sections, plus `matched` on every record, trap and task — the
globs and the tokens that brought each one in, so a caller can see *why*
something came back.

```sh
bin/cairn context frontend/lib/notes --json | jq '.paths[0].tasks'
```

`registry` is `null` for a path outside every registry, and `slices` is
empty for a path no slice owns. Both are answers, and the block prints
them as sentences.

## What it does not do

**It writes nothing** — no cache, no index, no generated page. Four
loads take about half a second, which is cheaper than being wrong about
what a cache holds.

**It reads no imports.** `may reach` is what the registry permits, not
what the code does. `bin/cairn arch check` is that comparison, and
`bin/cairn arch usage` the count behind it.

**It does not rank.** Every match is printed, in the order its record
was written. What matters most is the reader's judgement, and a tool
that guessed at it would be narrowing the argument rather than the
input.

## Structure

```text
bin/cairn_lib/context/
├── answer.py     one path -> slice, records, traps, tasks, read next
├── rendering.py  the block, and the JSON payload
└── cli.py        add_group(), the handler, and the loads
```

No `model.py` and no `loading.py`, which is the whole design: the model
is the other groups'. What it calls:

| Call                      | Owned by                              |
| ------------------------- | ------------------------------------- |
| `load_corpus`             | `adr/loading.py`                      |
| `Corpus.binding`          | `adr/model.py` — `adr for` calls the same one |
| `load_architecture`       | `arch/loading.py`, traps included     |
| `Architecture.owning` / `.overlapping` | `arch/model.py` — `arch check` uses the first |
| `touching`                | `provider.py` — one `roady` call, not an import |

## Exit codes

| Code | Meaning                                                    |
| ---- | ---------------------------------------------------------- |
| `0`  | the command succeeded, whatever it found                    |
| `1`  | the records could not be read                               |

There is no `2`. Nothing here is a finding: "no slice owns this path" is
an answer, and `arch check` is where the same fact is a defect. A `2`
is uv's, with a stderr line beginning `error:`, or a usage mistake,
after a `usage:` line; `env` exits `127` when uv is not on the PATH
([the README](../../README.md#exit-codes)).

## Tests

```sh
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
```

`test_context.py` builds the model directly rather than writing a
temporary repository. Everything this command reads is loaded and tested
beside the group that owns it; what is its own is what happens when four
answers meet — a directory reaching seven slices, a path no slice owns,
a path outside every registry, a trap whose page has to be named. The
command itself is driven through the top-level parser against this
repository, which is what it is about.
