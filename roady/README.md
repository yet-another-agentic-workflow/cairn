# roady

One entry point over the work records a project keeps: what is planned,
what is being worked on, what is done.

A roady goes ahead and sets the route up. That is what a roadmap is for,
and the one following it is usually an agent.

The project's **own** records — decisions, principles, slice registries,
traps, and what governs a path — are not here. They belong to
[`cairn`](../README.md), which lives in the directory above and ships as
its own tool: neither imports the other, each has its own configuration
file, its own conventions and its own test suite, and a project may
adopt either alone. A project that keeps its plan in Jira wants cairn
and not this.

```sh
bin/roady --help
bin/roady roadmap next
bin/roady roadmap status -d
bin/roady task path F048
bin/roady task new --type F --slug a-slug --title "A title" --dry-run
```

**[`WORKFLOW.md`](WORKFLOW.md) is one task from idea to merged**, as a
table of what to run and where. Start there; the pages below are the
detail behind it.

| Group     | Reads                                       | Reference |
| --------- | ------------------------------------------- | --------- |
| `roadmap` | the store                                    | [doc/reference/roadmap.md](doc/reference/roadmap.md) |
| `task`    | one task, and every branch, tree and file    | [doc/reference/task.md](doc/reference/task.md) |
| `rfc`     | the questions put to the maintainer          | [doc/reference/rfc.md](doc/reference/rfc.md) |
| `skills`  | the procedures this installation ships       | [doc/reference/skills.md](doc/reference/skills.md) |

Those pages are the reference. The overview above them is
[`doc/toolbox.md`](doc/toolbox.md), and the skills that use them are in
[`skills/`](skills/) — listed by `bin/roady skills list`, which is how a
project reaches one, by name rather than by a path into this checkout.

## Installation

uv and git — git because most of what `task` does is a question about
branches and working trees, uv for everything the launcher needs:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh    # or a package manager
```

**What uv buys.** `bin/roady` declares what it runs on in its first
lines — Python 3.11 or later, and PyYAML — and uv provides both, per
launcher, from its own cache. Nothing is installed into the machine's
Python, and the `python3` every other program gets stays the one it
was. The floor is cairn's too, so a machine running both needs one
Python for them.

**What it costs:**

* uv on every machine, and on the PATH of whatever runs roady — a git
  hook included. A git client without `~/.local/bin` on its PATH (an
  IDE, a GUI) cannot find it, and a pre-commit hook running `roady task
  check` then fails the commit where it used to find `python3`.
* About 5 ms a call over a plain `python3` start.
* One environment per launcher path, in uv's cache:
  `~/.local/bin/roady`, the checkout's `bin/roady` and each worktree's
  are three. Each is built from the cache on its first call and is not
  removed with the worktree.
* The first run on a machine needs the network, unless uv's cache
  already holds PyYAML and a Python 3.11 is installed.

Running a launcher as `python3 bin/roady` bypasses all of that, and so
does a `UV_PYTHON` naming an older Python, which uv only warns about.
The launcher refuses both below 3.11, naming the floor and the Python
it found.

There is nothing to build and nothing to register. What installation
means here is putting the name on the `PATH`, from the checkout:

```sh
ln -s "$PWD/bin/roady" ~/.local/bin/roady
```

`~/.local/bin` is already on the PATH of most distributions, nothing is
written outside the home directory, and `rm` on the link is the
uninstall. A symlink follows the checkout, so `git pull` is the upgrade.

**The name on the PATH is what makes it usable from a subdirectory.**
roady walks up from the *working* directory to find the project, so it
is meant to be run from wherever you are — and a relative
`../cairn/roady/bin/roady` is only correct from a project's root. An
alias in `~/.bashrc` does the same for a terminal and not for a git
hook, a script or an agent session, which is where most of these
commands actually run.

Where cairn is adopted too, it runs roady [over the seam](../README.md#the-seam)
by looking for this name on the PATH — so a linked roady is also what
makes `cairn context` report the tasks already in a path.

## The configuration

roady reads the work records of the repository it is **run in**, not of
the one it is installed in. It finds that repository the way git finds
`.git`: by walking up from the working directory. One directory, one
file per tool, because a repository may hold either tool alone.

**One filename, two shapes.** A `.cairn/roady.yml` that names a `store`
marks a repository; one that names none *is* a store's configuration,
and its own directory is the store:

```yaml
# <repository>/.cairn/roady.yml   — which board this project has
store: doc/roadmap

# <store>/.cairn/roady.yml        — what is true of the board itself
identity: {name: roady, email: roady@localhost}
overview:                    # left out: <store>/gen/tasks.csv
```

Everything beyond `store` is about the board rather than about the
project — `identity` is who commits to it, `overview` is a file inside
it — so it lives with the board. Nothing is declared twice, so nothing
can drift, and a file mixing the two shapes is refused by key.

A path is relative to the file's own directory unless it is absolute,
and `~` expands. `store` may name a directory outside the repository — a
store is single and shared and never a branch of the thing it describes,
which is what `../<project>-roadmap` is for. The store's own file is
optional; without it the defaults apply.

**Every worktree names the same store.** A relative `store` that leaves
the checkout — measured against the top of the worktree holding the
file — is read from the same place in the **main** worktree, the one
git lists first from every worktree of the repository. So a worktree
beside the main checkout, one far away and one a harness puts inside it
(`<repo>/.claude/worktrees/<name>/`) all print the main checkout's
`../roadmap`. A `store` that stays inside the checkout (`doc/roadmap`)
is each worktree's own copy, on its own branch. Without git, or with a
bare main, the checkout is its own anchor.

`identity` is who roady commits as when it writes to a store of its own.

`--roadmap <store>` names the store instead, for every command, before
the group, between group and command or after the command. It replaces
the store and nothing else: the store's own `roady.yml` supplies
`identity` and `overview`, and the repository worked on stays the
working directory's. It is also the fallback: asked about a store on
the command line, roady answers in a repository that has no `roady.yml`
at all. That is how `cairn context` reaches it. Only "no repository
found" falls back — a file that is there and will not be read has to
reach the user. There the store's parent stands in for the repository,
and it is a guess, so only `task touching`, `task deriving` and `task
path` — what cairn asks, all of them reads — are given it. Every other
command gets none, as in a store: `task accept` and `task check
--install-hook` refuse, and `task check` skips its path scan.

**The working directory is the only thing that says which repository.**
Not a stored path, not a flag's default, not an inferred sibling. A
project is worked by several worktrees at once, and a command that
resolved to any tree but the one it was run in would answer for
somebody else's branch with no error to notice. The main worktree
anchors the *store*, never the repository.

## Running from inside the store

The store is where every file a task skill writes actually lives, and
`roady task path <ID>` prints a directory in it. Commands run there,
because a board's questions were never about a checkout:

```sh
cd "$(roady roadmap store)/tasks/F074-slug"
roady roadmap status          # the same answer as from any worktree
roady task ready F074         # commits the store, as the store's identity
```

Discovery walks up for either of the two shapes and **prefers a
repository**: a store nested inside its own checkout resolves to the
checkout, so nothing is lost there. Only a walk that reaches the top
without finding one falls back to the store it passed. A directory is a
store because its `roady.yml` says so, never because of the files it
happens to hold.

**`task check` runs there, over the board alone.** The tier, duplicate
id and milestone rules read only the store; the path-reference scan
reads a working tree, and there is none, so it is skipped and stderr
says so. The store it read is the first line on stderr, from anywhere.

**Two commands need a working tree, and they refuse:**

```text
$ cd "$(roady roadmap store)" && roady task accept F074
error: 'task accept' reads a working tree, and /…/roadmap is a store
rather than one. Run it from the worktree holding the work; roady will
not name a checkout on your behalf, because a project is worked by
several at once.
```

`task check --install-hook` refuses the same way, saying it configures
a working tree's git. Neither names a checkout to
use instead — that is the whole point. Nothing is written per clone,
nothing points at anything, and a fresh clone of a store works with no
setup step.

**This repository has one too**, at cairn's root: one `.cairn/`
per repository, one file per tool, naming `../roadmap`.

## The store

A store is a directory, not a branch:

```text
<store>/
├── ROADMAP.md              what the store is, and how it is laid out
├── schema.yml              the format every record is read against
├── 00-RULES.md             the rules a record is written under
├── instructions.md         how the board is maintained
├── epics/                  one directory each
├── milestones/             one directory each, with the order
├── rfcs/                   one directory per question to the maintainer
│   └── vocabulary.yml          the words signals and perspectives use
└── tasks/                  one directory per task, in three tiers
    ├── <id>-<slug>/            the working set
    ├── backlog/                not started
    └── archive/                done, deprecated, cancelled
```

`rfcs/` exists once the store's `schema.yml` has an `rfc:` section; the
board's commands never read it.

It carries its own schema and its own rules, so it can be read without
the tool's copy — and so two stores can be at two versions of the format
without either one being wrong.

## The commit hook

`task check` runs before every commit in the repository whose store it
is, so a task named by its directory, a task in the wrong tier, an id
two directories claim, and a task and a milestone that contradict each
other can none of them reach a commit unnoticed:

```sh
bin/roady task check --install-hook
```

Worktrees sharing one `.git` are turned on together.

## The command-tree convention

> Every command sits under the noun it is about.

```text
roady roadmap  status | next | overview | search | store | friction
roady task     new | path | touching | deriving | organize | check |
               place | accept
roady rfc      new | path | check | waiting | show | state |
               perspective | review | outcomes | verdict | signed
roady skills   list | path | install
```

Everything but `roadmap friction` exists today. The planned half is
recorded here and nowhere else, so that the tasks adding those commands
do not each invent a shape; `doc/toolbox.md` carries only what ships.

`task touching` and `task deriving` are the convention holding under
load. Both are asked by cairn and answered here, and both sit under
`task`, because what they are about is tasks — not paths, and not
records.

## Structure

```text
bin/
├── roady                 entry point: sys.path, then roady_lib.cli.main
├── roady_lib/
│   ├── cli.py            prog="roady"; registers the groups; catches RoadyError
│   ├── configuration.py  which repository, the store, the identity
│   ├── documents.py      YAML: the parser, the one import guard, one emitter
│   ├── errors.py         RoadyError, the base every group raises under
│   ├── exits.py          EXIT_OK, EXIT_ERROR
│   ├── globs.py          could this glob and this path share a file
│   ├── repository.py     what git holds, and the writes
│   ├── roadmap/          the roadmap group; see doc/reference/roadmap.md
│   ├── rfc/              the rfc group; see doc/reference/rfc.md
│   ├── skills/           what ships beside the commands; doc/reference/skills.md
│   └── task/             the task group; see doc/reference/task.md
└── tests/
    ├── project/          the fixture store this suite is run against
    └── test_*.py         unittest, no third-party test dependency
```

`repository.py` belongs to no group: every git call goes through it —
what this working tree holds, what every branch and working tree
holds, which branch is checked out where, what a branch carries, what
is uncommitted, when one path was last committed, and the writes: a
rename, a staged file, a pathspec commit. It never reads an exit code as an
answer; `task/hook.py` is the one place that needs one, and says so.

The plural readers are there because a maintainer drives several
worktrees over one `.git`. Two questions the board asks reach past this
checkout — is this id free, and who is holding that task — and for both
the answer one working tree can give on its own is the wrong one.

`documents.py` holds the one PyYAML import guard and picks libyaml's
parser where the binding was built. Every record here is YAML and
`task check` reads every task in the store on every commit, so the
parser is on the path of the command that has to be cheap.

cairn has an `errors.py`, an `exits.py`, a `repository.py`, a
`documents.py` and a glob matcher too. They are not shared: a library
between two products that ship separately is a third thing to version.
Each copy holds only what its own tool uses.

## Exit codes

| Code | Meaning                                                  |
| ---- | -------------------------------------------------------- |
| `0`  | the command succeeded                                     |
| `1`  | the records could not be read, or the output not written  |
| `2`  | an answer of the group's own                              |

`roadmap next` returns `2` when it has nothing to recommend, `task
check` and `rfc check` when they found an error, and `task accept`,
`task place`, `rfc state`, `rfc review` and `rfc verdict` when a
precondition refuses — `rfc review` on a human's row, a row already
filled, a perspective with no pending agent row, an RFC that is not a
draft or proposed, an empty comment, a verdict outside the set, or an
`--option` on anything but an accept or naming no option of the RFC;
`rfc verdict` on an agent's row, an empty `--recorded-by`, an accept
with no `--option`, and the same others. All of them
are answers rather than failures, which is why none is `1` — a script
could not otherwise tell "not acceptable yet" from "git is missing".

`rfc verdict` writes into a human's row and never drops what the row
held. Every verdict ever recorded stays: a re-answer keeps the earlier
one. It moves into the row's `history`, and `rfc signed` lists them all.

The launcher's own failures are not answers: a `2` that uv returns
comes with a stderr line beginning `error:`, which roady prints only
with `1`; `env` exits `127` when uv is not on the PATH, and an
interpreter below 3.11 is refused with `1`. Nor is a usage mistake,
which also exits `2`, after a `usage:` line.

## Tests

```sh
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
```

**`bin/tests/project/` is a store, not a stub.** A schema, an epic, a
milestone, one task in each of the three tiers, and one task carrying
`derives_from`. Every test that reads a store reads it, and the command
tests run *in* it, because which repository a command works on is the
working directory's.

A project's own board is guarded by its own pre-commit hook running
`roady task check`. That is where "the hook misses `--no-verify`"
belongs, and it is not this repository.
