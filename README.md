# cairn and roady

Two tools over the records a project keeps.

**`bin/roady`** holds the **work** records: what is planned, what is
being worked on, what is done. **`bin/cairn`** holds the project's
**own** records: the decisions, the principles, the slice registries,
the traps, and what governs a path.

They are separate products. Neither imports the other, each has its own
configuration file, its own conventions and its own test suite, and a
project may adopt either alone — a team on Jira wants cairn's decision
and slice checks and no task lifecycle at all. They share a directory
here because they are developed together, not because they are one
program.

They meet in one place, and it is a command line rather than an import:
cairn asks roady which tasks are already in a path, and which tasks
derive from a record. [The seam](#the-seam) says how.

A cairn is a stack of stones earlier travellers leave so later ones find
the way. That is what these records are for, and the later traveller is
usually an agent. A roady is who goes ahead and sets the route up.

Both need Python 3 and PyYAML, plus git for the commands that ask what
the repository holds:

```sh
pip install pyyaml        # or: apt install python3-yaml
```

```sh
bin/cairn --help
bin/roady roadmap --help
bin/roady roadmap status
bin/roady task path F048
bin/roady task new --type F --slug a-slug --title "A title" --dry-run
bin/cairn adr for frontend/lib/notes
bin/cairn context frontend/lib/notes/presentation/notes_list.dart
```

| Tool    | Group     | Reads          | Reference                   |
| ------- | --------- | -------------- | --------------------------- |
| `roady` | `roadmap` | the store, `doc/roadmap/` here | [doc/roadmap.md](doc/roadmap.md) |
| `roady` | `task`    | one task, and every branch, tree and file | [doc/task.md](doc/task.md) |
| `cairn` | `adr`     | `doc/adr/` and `doc/principles/` | [doc/adr.md](doc/adr.md) |
| `cairn` | `arch`    | the two slice registries, and the traps | [doc/arch.md](doc/arch.md) |
| `cairn` | `context` | the three above, and roady over the seam | [doc/context.md](doc/context.md) |
| `cairn` | `guard`   | the hook payload on its stdin | [doc/guard.md](doc/guard.md) |

Those six are the reference. The overview above them is
[`doc/toolbox.md`](../doc/toolbox.md), which answers "which command
answers which question" for every command this repository is run with —
the toolchains and the by-hand checks as much as this tool.

## The seam

`cairn context <path>` reports the unfinished tasks already in a path,
and `cairn adr graph <id>` reports the tasks deriving from a record.
Both are statements about tasks, which cairn does not hold. It runs
roady instead:

```sh
roady task touching <path>... --json --roadmap <store>
roady task deriving <ID>      --json --roadmap <store>
```

`cairn.yml` names the provider and the store; cairn looks the provider
up on the path, or beside its own entry point. A provider that is not
roady is a different command printing the same two documents, which is
why there is no adapter class and no registry — the seam is the command
line, and `cairn_lib/provider.py` is the one module that knows it.

**Absent is not fatal.** A provider that is missing, exits non-zero or
prints something unreadable costs the section it would have filled and
warns on stderr. The other four sections are printed either way.

## The configuration

Each tool reads the records of the repository it is **run in**, not of
the one it is installed in. Each finds that repository the way git finds
`.git`: by walking up from the working directory for its own file in
`.cairn/` — `cairn.yml`, and `roady.yml`. Run outside one, they say what
they looked for and stop.

One directory, one file per tool, because a repository may hold either
tool alone.

That file says where each corpus starts. Every key may be left out, and
what is written below is what an absent key means:

```yaml
# .cairn/cairn.yml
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
```

```yaml
# .cairn/roady.yml
store:    doc/roadmap
identity: {name: roady, email: roady@localhost}
overview:                    # left out: <store>/gen/tasks.csv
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
version accepts, and there is no dispatch table behind it. `store` is
what cairn passes to it, so the store a project declares is the store
its questions are answered from.

`identity` is who roady commits as when it writes to a store of its
own. It is read and checked, and applied by no command yet: while the
store shares a repository with the product, a commit under roady's name
would be a commit the maintainer did not make.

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
bin/roady task check --install-hook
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
roady roadmap  status | next | overview | friction
roady task     new | path | touching | deriving | organize | check |
               place | accept
cairn guard    bash
cairn adr      for | graph | rests-on | check | list | audit
cairn arch     check
cairn context  <path>
```

`roadmap`, `guard bash`, `task new`, `task path`, `task touching`,
`task deriving`, `task organize`, `task place`, `task check` and
`task accept`, `adr for`, `adr graph`, `adr rests-on`, `adr check` and
`adr list`, `arch check`, and `context`, exist today. The rest is the
planned tree and nothing else — no stub parsers, no placeholder
modules — recorded here so that the tasks adding those commands do not
each invent a shape.

The planned half stays here and reaches no further. `doc/toolbox.md`
carries only what ships, so that a command without a row there can be
read as unshipped — a property mirroring this tree into it would
destroy, and the tasks adding those commands already look here.

The tree is what makes a command findable without reading the source: a
question about a decision starts at `cairn adr`, a question about where
work stands at `roady roadmap`. Which tool a noun belongs to is the same
question one step up — the work records, or the project's own.

**About, not reads.** A command routinely reads more than its own noun's
data — `arch check` joins the registries against every file the
repository tracks, `task check` reads every file too, `roadmap friction`
reads the result files of a range of tasks. What places a command is its
subject.

`task touching` and `task deriving` are the rule holding under load.
Both are asked by cairn and answered by roady, and both sit under
`task`, because what they are about is tasks — not paths, and not
records.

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
│   ├── provider.py       the seam: the two questions roady answers
│   ├── errors.py         CairnError, the base every group raises under
│   ├── exits.py          EXIT_OK, EXIT_ERROR
│   ├── repository.py     what git tracks
│   ├── adr/              the decision graph; see doc/adr.md
│   ├── arch/             the slice registries and the traps; see doc/arch.md
│   ├── context/          the join, over three groups and the seam
│   └── guard/            the tool hook; see doc/guard.md
├── roady                 entry point: sys.path, then roady_lib.cli.main
├── roady_lib/
│   ├── cli.py            prog="roady"; registers the groups; catches RoadyError
│   ├── configuration.py  which repository, the store, the identity
│   ├── errors.py         RoadyError, the base every group raises under
│   ├── exits.py          EXIT_OK, EXIT_ERROR
│   ├── globs.py          could this glob and this path share a file
│   ├── repository.py     what git holds, and the writes
│   ├── roadmap/          the roadmap group; see doc/roadmap.md
│   └── task/             the task group; see doc/task.md
├── doc/                  one reference file per group, for both tools
├── tests/                cairn's suite
└── roady_tests/          roady's suite
```

**Four things appear twice, and that is the design.** `errors.py`,
`exits.py`, `repository.py` and the glob matcher — `adr/globs.py` here,
`globs.py` there — are conventions and plumbing, not shared code: a
library between two products that ship separately is a third thing to
version, and the moment it exists both tools acquire a dependency
neither wanted. Each copy holds only what its own tool uses: cairn's
`repository.py` is `tracked_files` and nothing else, and roady's glob
matcher drops the half that asks whether a glob covers one exact file,
which only `adr check` needs. If a module appears that both tools
import, the split has not happened.

`repository.py` belongs to no group: every git call a tool makes goes
through it. roady's reads what is tracked, what every branch and working
tree holds, which branch is checked out where, what the branch carries
and what is uncommitted, and writes a rename, a staged file and an
amend; cairn's asks one question, what is tracked, because no question
about a decision or a slice needs the rest. Neither reads an exit code
as an answer; `roady_lib/task/hook.py` is the one place that needs one,
and says so.

The plural readers are there because the maintainer drives three
worktrees over one `.git`. Two questions the board asks reach past this
checkout — is this id free, and who is holding that task — and for both
the answer one working tree can give on its own is the wrong one.

`cairn_lib` and `roady_lib` rather than `cairn` and `roady`, because a
package cannot share a name with the executable beside it.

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
