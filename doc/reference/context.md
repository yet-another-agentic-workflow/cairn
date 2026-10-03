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

The answer for one path:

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
| `slice`      | the registries the project's slice schema declares, as `<registry>/<id>` |
| `may reach`  | that slice's `may_depend_on`: the slice reached, and the port |
| `exceptions` | its `approved_exceptions`: how many, what, and from where |
| `binds`      | `doc/adr/` and `doc/principles/` — the same answer `adr for` gives |
| `traps`      | the `trap:` blocks in the documentation whose `binds` cover the path |
| `tasks`      | the unfinished tasks whose description or plan names the path |
| `read next`  | the slice's `doc:` pages, then the traps' headings      |

**The query does not have to exist.** Asking about a file you are about
to write is the main case, and it is why every match is a glob question
rather than a directory listing.

### Any form of a path is the same question

Every glob the answer is made of is written relative to the repository
root, so a path is turned into that form before anything is asked:

```text
frontend/lib/notes/note.dart                         as the records name it
{keepclone}/keepclone/frontend/lib/notes/note.dart   absolute
lib/notes/note.dart                  from frontend/, relative to where you are
frontend/lib/notes/note.dart         from frontend/, as the records name it
```

All four print the same answer, under the first spelling — which is
also the `path` in `--json` and what roady is asked. Two spellings of
one file are one query.

**A relative path means "from where you stand"**, as in every other
tool, and the root is the fallback — an agent in `frontend/` also types
the last line, the form every record uses. Which one was meant is read
off the disk: under each, how many leading components of the path
exist — all of them when the file does. The reading that gets further
is asked:

| Gets further          | What is asked                   | From `backend/`, e.g.          |
| --------------------- | ------------------------------- | ------------------------------ |
| from where you stand  | the path from where you stand   | an existing `src/…/Service.kt` |
| from the root         | the path from the root          | `backend/src/…/sync/NewThing.kt` |
| neither, a tie at one or more | the path from where you stand, the root's noted | `README.md` |
| neither, a tie at one place through a link | the path from the root | `shared/x.kt`, `backend/shared -> ../shared` |
| neither, nothing of it exists | the path from where you stand | `NewThing.kt`            |

The one count serves the file that exists and the file about to be
written alike: `backend/src/main/kotlin/…/sync/newpkg/NewThing.kt` is
the root's, because `backend/src/…/sync/` is there and nothing of
`backend/backend/` is, though `newpkg/` is new. The last row is a new
name, placed where a shell would place it. The reading from the root
counts only while it stays inside the root: `../x` climbs out of where
you stand, not out of the root. An absolute path is read once. `..` is
folded without touching the disk, because the file may not exist yet;
only a path that then lands outside is resolved, for a prefix spelled
through a symlink.

**When the two get equally far, the answer says which it passed
over.** From `backend/`, `README.md` is `backend/README.md`, and the
root has a `README.md` too. The answer is about the first; a note under
the path names the second:

```text
backend/README.md
also: README.md from the root is {keepclone}/keepclone/README.md; give an
      absolute path for that one

slice      outside every registry — no registry root covers this path
...
```

The note is in the block, beside the path it concerns, rather than on
stderr, where an agent reading the answer might never look; the exit
code is the answer's. It is in the text only: `--json` carries no note.
Nothing is noted when as far as both got is one place — a link to the
root's, where the root's spelling is the answer, being the one every
glob is written in; the link's would be outside every slice — or when
the root's reading holds the other: `lib` from `lib/`
beside a `lib/lib/` is that, and the root's `lib` already holds it. A
tie at nothing is not noted either: `new.dart` from `lib/` is a new
name, and `.` is `lib` itself. Two spellings passing over the same file
note it once.

**A path outside the checkout is refused**, every such path named, with
the checkout it was measured against, and nothing else is printed:

```text
error: outside the checkout this was run in ({keepclone}/keepclone): /tmp/scratch.dart
```

Answering it would print `outside every registry`, true of the string
and false of the file somebody meant — the confident wrong answer this
replaces. **So is a path in another worktree nested in this one**, such
as `.claude/worktrees/<name>/…` asked from the main checkout: it is
inside the root on paper, and its files are that worktree's. The
deepest worktree `git worktree list` names for a path is the one it
belongs to. The exit code of every refusal is 1, as for anything else
the command could not do.

### Several paths are one block

Paths asked together are usually neighbours, and a block each printed
the same slice, reach, records and pages once per path. They are one
block instead, numbered in its header. Each item prints once; an item
only some of the paths have is followed by `for` and their numbers, and
so is the `none` line of the paths nothing matched — every path still
gets an answer in every section.

```text
1  frontend/lib/notes/presentation/notes_list.dart
2  frontend/lib/core/theme/colours.dart

slice      frontend/notes  Notes, documents, labels, the editor, the list and
                           the trash
           for 1
may reach  core      frontend/lib/core/**
           ...
exceptions none
slice      frontend/core  Shared plumbing
           for 2
may reach  nothing
exceptions none
binds      ADR-0013  system  accepted  Deletion converges through trashed
                                       state; purge is a separate act
           for 1
           ADR-0022  client  accepted  Every feature is a module that wires
                                       itself
traps      AppBar applies surfaceTint at elevation 3
           for 2
           none bind this path
           for 1
tasks      no task names this path
read next  frontend/doc/slices/notes/notes.md
           for 1
           ...
```

An item with no `for` line is every path's — `ADR-0022` above. A run
of three or more numbers is written as its ends, `for 1, 2, 4–6`, and a
list too long for the line wraps under its first number. One path
prints as it always did: no numbers and no `for`. `--json` is not
merged: it stays one entry per path given — a path given twice is two
entries — because a program pays nothing for the repetition and the
shape is a contract.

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
├── query.py      a path as typed -> as the repository names it, or none
├── answer.py     one path -> slice, records, traps, tasks, read next
├── rendering.py  the block over every path, and the JSON payload
├── errors.py     ContextError: a path the command will not answer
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
| `1`  | the records could not be read, or a path is refused: outside the checkout, or in another worktree |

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
a path outside every registry, a trap whose page has to be named, one
block over paths that share some of it. One literal pins that a single
path prints what it printed before paths were merged. The command
itself is driven through the top-level parser in the fixture project
under `bin/tests/project/`, from its root, from a directory below it and
through a symlink; and in a copy of it made a repository in a temporary
directory, with a worktree nested inside, for the paths it refuses.
