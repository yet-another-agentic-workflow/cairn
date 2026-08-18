# cairn

One entry point over the records this project keeps: the roadmap, and the
groups that follow it.

A cairn is a stack of stones earlier travellers leave so later ones find
the way. That is what these records are for, and the later traveller is
usually an agent.

It needs Python 3 and PyYAML, plus git for the commands that ask what the
repository holds:

```sh
pip install pyyaml        # or: apt install python3-yaml
```

```sh
bin/cairn --help
bin/cairn roadmap --help
bin/cairn roadmap status
bin/cairn task path F048
bin/cairn task new --type F --slug a-slug --title "A title" --dry-run
bin/cairn adr for frontend/lib/notes
bin/cairn context frontend/lib/notes/presentation/notes_list.dart
```

| Group     | Reads          | Reference                        |
| --------- | -------------- | -------------------------------- |
| `roadmap` | `doc/roadmap/` | [doc/roadmap.md](doc/roadmap.md) |
| `task`    | one task, and every branch, tree and file | [doc/task.md](doc/task.md) |
| `adr`     | `doc/adr/` and `doc/principles/` | [doc/adr.md](doc/adr.md) |
| `arch`    | the two slice registries, and the traps | [doc/arch.md](doc/arch.md) |
| `context` | all four of the above, keyed by a path | [doc/context.md](doc/context.md) |
| `guard`   | the hook payload on its stdin | [doc/guard.md](doc/guard.md) |

Those six are the reference. The overview above them is
[`doc/toolbox.md`](../doc/toolbox.md), which answers "which command
answers which question" for every command this repository is run with —
the toolchains and the by-hand checks as much as this tool.

## The configuration

cairn reads the records of the repository it is **run in**, not of the
one it is installed in. It finds that repository the way git finds
`.git`: by walking up from the working directory for `.cairn/cairn.yml`.
Run outside one, it says what it looked for and stops.

That file says where each corpus starts. Every key may be left out, and
what is written below is what an absent key means:

```yaml
records:
  adr:        doc/adr        # the decisions, and their schema
  areas:      doc/areas.yml  # the vocabulary both kinds share
  principles: doc/principles

architecture:
  slices: doc/architecture/slices/schema.yml
  traps:  doc/architecture/traps/schema.yml

roadmap:
  provider: roady
  store:    doc/roadmap

output:
  overview:                  # left out: <store>/gen/tasks.csv
```

A path is relative to the repository root unless it is absolute, and `~`
expands. A key the tool does not know is refused by name rather than
ignored, because a silently dropped key makes a misconfiguration look
like a default.

The file says where a corpus *starts*, never what it holds. The slice
registries name their own directories inside the architecture schema and
the record file names are globs in `adr/loading.py`; neither is a key
here.

`roadmap.provider` names the tool that holds the work records. It is an
integration point rather than a plugin: `roady` is the only value this
version accepts, and there is no dispatch table behind it. What the key
buys today is that the seam is named where a reader will look for it.

## The commit hook

`task check`, then `adr check`, then `arch check` run before every
commit, so that a task named by its directory, a task in the wrong tier,
an id two directories claim, a task and a milestone that contradict each
other, a decision graph with a dangling reference or a cycle in it, a
slice registry that has stopped describing the code, and a trap bound to
a path that moved can none of them reach a commit unnoticed. The hook script is tracked —
`.githooks/pre-commit` — and turning it on is once per clone, because
`core.hooksPath` is git config rather than repository content:

```sh
bin/cairn task check --install-hook
```

Worktrees sharing one `.git` are turned on together. What the hook
enforces, and the one file exempt from it, is in
[doc/task.md](doc/task.md), [doc/adr.md](doc/adr.md#the-hook) and
[doc/arch.md](doc/arch.md#the-hook).

## The tool hook

`guard bash` runs before every Bash call the agent makes, and refuses
one that would run `fvm` outside `frontend/`, or `flutter` or `dart`
without `fvm`. It is configured in the tracked `.claude/settings.json`,
so every worktree reads the same hook, and it needs nothing installed —
but Claude Code asks the maintainer to approve a project hook once per
worktree, and until then the guard is inert. `/hooks` lists what a
session actually loaded.

A refusal names the command to send instead, so the agent corrects
itself. What is refused, what passes, and what the guard cannot see is
in [doc/guard.md](doc/guard.md).

The two hooks are the same idea at two moments — a rule that was
violated twice stops being prose and becomes something that fails
([P003](../doc/principles/P003-repeated-violation-becomes-a-guard.md)).
They share no code: one runs at commit time over the repository, the
other before a tool call over one string.

## The command-tree convention

> Every command sits under the noun it is about.

```text
cairn roadmap  status | next | overview | friction
cairn task     new | path | organize | check | place | accept
cairn guard    bash
cairn adr      for | graph | rests-on | check | list | audit
cairn arch     check
cairn context  <path>
```

`roadmap`, `guard bash`, `task new`, `task path`, `task organize`,
`task place`, `task check` and `task accept`, `adr for`, `adr graph`,
`adr rests-on`, `adr check` and `adr list`, `arch check`, and `context`,
exist today. The rest is the planned tree and nothing else — no stub
parsers, no placeholder modules — recorded here so that the tasks adding
those commands do not each invent a shape.

The planned half stays here and reaches no further. `doc/toolbox.md`
carries only what ships, so that a command without a row there can be
read as unshipped — a property mirroring this tree into it would
destroy, and the tasks adding those commands already look here.

The tree is what makes a command findable without reading the source: a
question about a decision starts at `cairn adr`, a question about where
work stands at `cairn roadmap`.

**About, not reads.** A command routinely reads more than its own noun's
data — `arch check` joins the registries against every file the
repository tracks, `task check` reads every file too, `roadmap friction`
reads the result files of a range of tasks. What places a command is its
subject.

**`context` is the exception, and the only one.** It answers "what
governs this path?" by returning the slice and its rules, the binding
decisions, the traps aimed at that path, and the open tasks touching it.
Four nouns, none of them the subject — the subject is the path. Filing it
under any one group would hide it from the other three: nobody looks
under `arch` for which tasks touch a file. A cross-cutting query is a
better thing to name as an exception than to misfile.

It owns no data to go with the exception: no loader, no format, no
cache. Anything it needed that a group could answer was lifted into that
group — `Corpus.binding` is called by `adr for` and by `context` alike —
so the join can never disagree with the commands it joins.

That is the exception's boundary too. A second bare verb wants a very
good reason; the test it has to pass is `context`'s — that every group in
the tree is one of its inputs, and none of them is its subject.

## Structure

```text
bin/
├── cairn                 entry point: sys.path, then cairn_lib.cli.main
├── cairn_lib/
│   ├── cli.py            prog="cairn"; registers the groups; catches CairnError
│   ├── configuration.py  which repository, and where its records are
│   ├── errors.py         CairnError, the base every group raises under
│   ├── exits.py          EXIT_OK, EXIT_ERROR
│   ├── repository.py     what git holds, and the writes
│   ├── roadmap/          the roadmap group; see doc/roadmap.md
│   ├── task/             the task group; see doc/task.md
│   ├── adr/              the decision graph; see doc/adr.md
│   ├── arch/             the slice registries and the traps; see doc/arch.md
│   ├── context/          the join over all four; see doc/context.md
│   └── guard/            the tool hook; see doc/guard.md
├── doc/                  one reference file per group
└── tests/                unittest, no third-party test dependency
```

`repository.py` belongs to no group: every git call this tool makes goes
through it — reading what is tracked, what every branch and working tree
holds, which branch is checked out where, what the branch carries and
what is uncommitted, and writing a rename, a staged file and an amend.
It never
reads an exit code as an answer; `task/hook.py` is the one place that
needs one, and says so.

The plural readers are there because the maintainer drives three
worktrees over one `.git`. Two questions the board asks reach past this
checkout — is this id free, and who is holding that task — and for both
the answer one working tree can give on its own is the wrong one.

`cairn_lib` rather than `cairn`, because the package cannot share a name
with the executable beside it.

Adding a **command** to a group is one `add_parser` call plus a handler
inside that group. Adding a **group** is one module exposing
`add_group(groups)`, listed in `GROUPS` in `cairn_lib/cli.py`.

The entry point knows the list of groups and nothing about any command.
It does not load anything either: a group loads what it reads, so a group
with no roadmap to read does not pay for one. What it does own is the
failure path — it catches `CairnError` and `OSError`, prints `error: …`
to stderr and exits 1, so every group reports a failure the same way.

## Exit codes

| Code | Meaning                                                    |
| ---- | ---------------------------------------------------------- |
| `0`  | the command succeeded                                       |
| `1`  | the records could not be read, or the output not written    |
| `2`  | an answer of the group's own                                |

`0` and `1` are in `exits.py` and belong to every group. A group may add
codes above them for answers of its own: `roadmap next` returns `2` when
it has nothing to recommend, `task check` when it found a task named by
its path, one sitting in the wrong tier, an id claimed twice or a task
and a milestone that disagree, `adr check` when the decision graph
breaks one of its rules, and `task accept` and `task place` when a
precondition refuses. All of them are answers rather than failures, which
is why none is `1` — a script could not otherwise tell "not acceptable
yet" from "git is missing".

`guard bash` is the one command that returns `0` on every path,
including its own failures. Its verdict is a payload the harness reads,
and it runs in front of every Bash call: a guard that turned a bug of
its own into a blocked call would be worse than no guard.

## Tests

```sh
python3 -m unittest discover -s bin/tests
```

`test_cairn.py` covers the tree itself — that `--help` names the groups,
that asking for no group fails cleanly, and that the roadmap the tool
defaults to is the one in this repository. That last one matters because
every other test passes `--roadmap`, so without it the default could
point at nothing and the suite would still be green.

`test_task.py` carries the same kind of backstop for the commit hook: it
runs the scan over this repository, asks the same repository whether
every task sits in the tier its status implies, sweeps every branch and
working tree for an id claimed twice, and asks whether any task and
milestone contradict each other. The hook misses a commit made with
`--no-verify` and every clone where it was never turned on; the suite
does not.

`test_guard.py` carries one too, for the same reason and the other hook:
the four toolchain commands `CLAUDE.md` documents are asked of the real
repository root, so a root that resolved anywhere would not pass
unnoticed.

`test_adr.py` runs `adr check` over this repository's own records, and
asks every `binds` glob in the corpus whether it still matches a tracked
file and overlaps the directory above it — a glob the matcher misses is
a decision an agent never sees, which is the failure that group exists
to prevent.

`test_arch.py` does the same for the registries: the check over this
repository finds nothing, every declared root holds tracked files, every
slice carries both its halves, every trap binds a path this repository
tracks, and the approved-exception count is asserted at the number it
stands at. That last one is a ratchet — one more tolerated reach-through
means editing a test, which is where that decision belongs.

`test_context.py` needs no backstop of its own: what `context` reports
is what the other three groups answered, and each of them is guarded
where it lives. What it tests is the join — a directory that reaches
seven slices, a path no slice owns, a path outside every registry — and
it builds the model directly rather than writing a repository to read.

Every backstop reads. None of them calls `task organize` or `task new` — a
test that moved this repository's task directories, or created a task in
it, would rewrite the tree as a side effect of running the suite. The
writers are exercised against temporary `git init` trees instead, and
`task new` is driven through the CLI only on the paths that refuse or
rehearse.
