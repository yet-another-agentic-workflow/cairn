# cairn

One entry point over the records a project keeps: its decisions, its
principles, its slice registries, its traps, and what governs one path.

A cairn is a stack of stones earlier travellers leave so later ones find
the way. That is what these records are for, and the later traveller is
usually an agent.

The **work** records — what is planned, what is being worked on, what is
done — are not here. They belong to [`roady`](roady/README.md), which
lives in this repository and ships as its own tool: neither imports the
other, each has its own configuration file, its own conventions and its
own test suite, and a project may adopt either alone. A team on Jira
wants cairn's decision and slice checks and no task lifecycle at all.

```sh
bin/cairn --help
bin/cairn adr for frontend/lib/notes
bin/cairn adr graph ADR-0012
bin/cairn adr audit
bin/cairn arch check
bin/cairn context frontend/lib/notes/presentation/notes_list.dart
```

| Group     | Reads                                    | Reference |
| --------- | ---------------------------------------- | --------- |
| `adr`     | the decisions and the principles          | [doc/reference/adr.md](doc/reference/adr.md) |
| `arch`    | the slice registries, and the traps       | [doc/reference/arch.md](doc/reference/arch.md) |
| `context` | the two above, and roady over the seam    | [doc/reference/context.md](doc/reference/context.md) |
| `friction`| the inbox of what got in the way          | [doc/reference/friction.md](doc/reference/friction.md) |
| `guard`   | the hook payload on its stdin             | [doc/reference/guard.md](doc/reference/guard.md) |
| `skills`  | the procedures this installation ships    | [doc/reference/skills.md](doc/reference/skills.md) |

Those six are the reference. The overview above them is
[`doc/toolbox.md`](doc/toolbox.md), which answers "which command answers
which question".

## Installation

uv and git — git for the commands that ask what the repository holds,
uv for everything the launcher needs:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh    # or a package manager
```

**What uv buys.** `bin/cairn` declares what it runs on in its first
lines — Python 3.11 or later, and PyYAML — and uv provides both, per
launcher, from its own cache. Nothing is installed into the machine's
Python, and the `python3` every other program gets stays the one it
was. 3.11 is the floor because it is the first Python with a TOML
reader, `tomllib`, in its standard library.

**What it costs:**

* uv on every machine, and on the PATH of whatever runs a tool. A git
  client without `~/.local/bin` on its PATH — an IDE, a GUI — cannot
  find it, and this repository's pre-commit hook then refuses the commit
  with `env: 'uv': No such file or directory` and exit 1.
* About 5 ms a call over a plain `python3` start.
* One environment per launcher path, in uv's cache:
  `~/.local/bin/cairn`, the checkout's `bin/cairn` and each worktree's
  are three. Each is built from the cache on its first call and is not
  removed with the worktree.
* The first run on a machine needs the network, unless uv's cache
  already holds PyYAML and a Python 3.11 is installed.

Running a launcher as `python3 bin/cairn` bypasses all of that, and so
does a `UV_PYTHON` naming an older Python, which uv only warns about.
The launcher refuses both below 3.11, naming the floor and the Python
it found.

There is nothing to build. What installation means here is putting the
two names on the `PATH`, from the checkout:

```sh
ln -s "$PWD/bin/cairn"       ~/.local/bin/cairn
ln -s "$PWD/roady/bin/roady" ~/.local/bin/roady
```

`~/.local/bin` is already on the PATH of most distributions, nothing is
written outside the home directory, and `rm` on the two links is the
uninstall. A symlink follows the checkout, so `git pull` is the upgrade.

**Link both, or link neither.** Two reasons, and each one alone is
enough:

* A relative `../cairn/bin/cairn` is only correct from a project's
  root. The tool walks up from the *working* directory to find the
  project, so it is meant to be run from wherever you are — and a
  command run in `frontend/lib/` has no such relative path.
* cairn runs roady [over the seam](#the-seam) by name: the PATH first,
  and beside its own entry point second. In a checkout the two are in
  different directories, so the second lookup finds nothing and the
  answer degrades to a warning.

An alias in `~/.bashrc` does neither of those for a git hook, a script
or an agent session, which is where most of these commands actually run.

**The skills are a second installation, and a separate one.** The two
names above are what a person and a script run; the skills are what an
agent follows, and a harness has to be told where they are. For Claude
Code this checkout is itself a plugin marketplace — the manifest is
`.claude-plugin/`, and the bash guard comes with it — so registering it
once per machine and enabling it per project is the whole of it:

```sh
claude plugin marketplace add "$PWD"
claude plugin install cairn@cairn --scope project   # from the project
```

Project scope writes the enablement into that repository's tracked
`.claude/settings.json`, so every clone and every worktree of it
inherits the skills with nothing further to run. They are read from
`skills/` and `roady/skills/` in place, which makes `git pull` the
upgrade here too, and they are reached under the plugin's name:
`/cairn:task-create`, not `/task-create`.

For a harness that is not Claude Code, `cairn skills install
<directory>` links them wherever that harness reads — see
[`doc/reference/skills.md`](doc/reference/skills.md#skills-install).

## The configuration

cairn reads the records of the repository it is **run in**, not of the
one it is installed in. It finds that repository the way git finds
`.git`: by walking up from the working directory for `.cairn/cairn.yml`.
Run outside one, it says what it looked for and stops.

**The working directory is the only thing that says which repository.**
Not a stored path, not a flag's default, not an inferred sibling. Every
record cairn reads is a fact about one working tree, a project is worked
by several at once, and a command that resolved to any tree but the one
it was run in would answer for somebody else's branch with no error to
notice. That includes the roadmap store: cairn refuses there, because
there is no project in it to answer for.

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

toolchain:
  pins:                   # where a pinned toolchain runs; order means
    - frontend            # something, see doc/reference/guard.md
    - mobile

roadmap:
  provider: roady
  store:    doc/roadmap

friction:
  store:                  # no default: unset means this project keeps none
```

A path is relative to the repository root unless it is absolute, and `~`
expands. A key the tool does not know is refused by name rather than
ignored, because a silently dropped key makes a misconfiguration look
like a default.

**A relative path that leaves the checkout is read from the main
worktree.** Whether it leaves is measured against the top of the
worktree holding the file; one that stays inside is that worktree's own
copy. One that leaves — `../roadmap`, `../friction` — names something
every worktree shares, so it is resolved from the same place in the
main worktree, the one `git worktree list` names first. A worktree a
harness nests at `.claude/worktrees/<name>/` then finds the store beside
the main checkout rather than a directory beside itself that nobody
created. The root stays the working directory's; an absolute path is
untouched; with no git, no repository or a bare main, the path resolves
from the root as it always did. git is asked only when a declared path
leaves the root at all. roady resolves its `store` by the same rule.

The file says where a corpus *starts*, never what it holds. The slice
registries name their own directories inside the architecture schema and
the record file names are globs in `adr/loading.py`; neither is a key
here.

`toolchain.pins` is the one key that is a list, and the one whose order
is read: `guard bash` refuses a Flutter call outside those directories,
and the first of them is where a refusal sends a call that names no
package.

`friction.store` is the one path that points **outside** the repository
by design: several worktrees share one project's inbox, so a store in
the tree would either silo per worktree or have to be tracked. It is the
one key with no default, because a directory nobody created would be
indistinguishable from an empty inbox.

**This repository has one too.** cairn keeps records of its own — three
principles, the two schemas it reads them against, and its work in
[a sibling store](#the-work-records). It declares no slice registry:
`arch check` is a query cairn answers *for a project*, and
`bin/tests/project/` is the project it is exercised against.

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

## The work records

cairn's own roadmap is a sibling directory, named by `store:` in
`.cairn/roady.yml` and printed by `roady/bin/roady roadmap store`, read by
roady. A store is single and shared and never a branch of the thing it
describes: branching one is what produced cross-worktree id collisions
and a status stuck on a branch until merge. The declared path leaves the
checkout, so both tools read it from the main worktree, and it resolves
identically from each working tree — a sibling of the main checkout or
one nested inside it.

## The commit hook

`.githooks/pre-commit` runs both suites and `adr check`. It is tracked,
and turning it on is once per clone, because `core.hooksPath` is git
config rather than repository content:

```sh
git config core.hooksPath .githooks
```

## The tool hook

`guard bash` runs before every Bash call an agent makes, and refuses one
that would run a pinned toolchain outside the directories the project
pins it in, in any worktree of the repository, or a `pkill -f` whose
pattern matches the shell running it. It answers a
`PreToolUse` payload on stdin and prints a refusal naming why and,
wherever one can be shown to pass, the command to send instead, so the
agent corrects itself. What is refused, what
passes, and what the guard cannot see is in
[doc/reference/guard.md](doc/reference/guard.md).

The two hooks are the same idea at two moments — a rule that was
violated twice stops being prose and becomes something that fails
([P003](doc/principles/P003-repeated-violation-becomes-a-guard.md)).
They share no code: one runs at commit time over the repository, the
other before a tool call over one string.

## The command-tree convention

> Every command sits under the noun it is about.

```text
cairn guard    bash
cairn adr      for | graph | rests-on | check | list | audit
cairn arch     check | usage
cairn friction list | store
cairn skills   list | path | install
cairn context  <path>
```

Every one of those exists. The tree is where a planned command would
be recorded — here and nowhere else, no stub parsers and no placeholder
modules — so that the task adding it does not have to invent a shape.
`doc/toolbox.md` carries only what ships, so a command without a row
there reads as unshipped.

**About, not reads.** A command routinely reads more than its own noun's
data — `arch check` joins the registries against every file the working
tree holds. What places a command is its subject.

**`context` is the exception, and the only one.** It answers "what
governs this path?" with the slice and its rules, the binding decisions,
the traps aimed at that path, and the open tasks touching it. Four
nouns, none of them the subject — the subject is the path. Filing it
under any one group would hide it from the other three. It owns no data
to go with the exception: no loader, no format, no cache. A second bare
verb wants a very good reason.

## Structure

```text
bin/
├── cairn                 entry point: sys.path, then cairn_lib.cli.main
├── cairn_lib/
│   ├── cli.py            prog="cairn"; registers the groups; catches CairnError
│   ├── configuration.py  which repository, and where its records are
│   ├── documents.py      YAML: the parser, and the one import guard
│   ├── provider.py       the seam: the two questions roady answers
│   ├── errors.py         CairnError, the base every group raises under
│   ├── exits.py          EXIT_OK, EXIT_ERROR
│   ├── repository.py     what the working tree holds; which worktrees
│   ├── adr/              the decision graph; see doc/reference/adr.md
│   ├── arch/             the registries and the traps; doc/reference/arch.md
│   ├── context/          the join, over three groups and the seam
│   ├── friction/         the inbox; see doc/reference/friction.md
│   ├── guard/            the tool hook; see doc/reference/guard.md
│   └── skills/           what ships beside the commands; doc/reference/skills.md
└── tests/
    ├── project/          the fixture project this suite is run against
    └── test_*.py         unittest, no third-party test dependency
```

`repository.py` belongs to no group and asks git two questions: which
files are in this working tree, and which working trees share this
repository? `documents.py` is the other of the two: every
record here is YAML, so it holds the one import guard and picks
libyaml's parser where the binding was built — about eight times faster
than the pure-Python one on this project's schemas, which shows on
`context` and on `arch check` because both run on a path nobody should
have to think about.

roady has modules of both names. They are not shared — a library between
two products that ship separately is a third thing to version, and the
moment it exists both tools acquire a dependency neither wanted. If a
module appears that both tools import, the split has not happened.

`cairn_lib` rather than `cairn`, because a package cannot share a name
with the executable beside it.

Adding a **command** to a group is one `add_parser` call plus a handler
inside that group. Adding a **group** is one module exposing
`add_group(groups)`, listed in `GROUPS` in `cairn_lib/cli.py`. The entry
point knows the list of groups and nothing about any command.

## Exit codes

| Code | Meaning                                                  |
| ---- | -------------------------------------------------------- |
| `0`  | the command succeeded                                     |
| `1`  | the records could not be read, or the output not written  |
| `2`  | an answer of the group's own                              |

`0` and `1` are in `exits.py` and belong to every group. `adr check`
returns `2` when the decision graph breaks one of its rules — an answer
rather than a failure, which is why it is not `1`: a script could not
otherwise tell "the graph is broken" from "git is missing".

The launcher's own failures are not answers: a `2` that uv returns
comes with a stderr line beginning `error:`, which cairn prints only
with `1`; `env` exits `127` when uv is not on the PATH, and an
interpreter below 3.11 is refused with `1`. Nor is a usage mistake,
which also exits `2`, after a `usage:` line.

`guard bash` is the one command that returns `0` on every path,
including its own failures. Its verdict is a payload the harness reads,
and it runs in front of every Bash call: a guard that turned a bug of
its own into a blocked call would be worse than no guard.

## Tests

```sh
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
```

On the floor rather than on the newest Python uv has, because the floor
is where a newer-only construct breaks. `test_interpreter.py` reads that
floor out of `bin/cairn` and fails the suite on anything older, so a run
on an older `python3` is a named failure rather than a quiet pass.

**`bin/tests/project/` is a project, not a stub.** A corpus with a
vocabulary, two decisions and a principle; two slices with a declared
port, an approved exception and a trap; a Dart package for the import
scan to read; and a roadmap store, so `context` answers all five
sections here and the last one through a real `roady` call. Every test
that reads a repository reads it, and the command tests run *in* it,
because no command takes a corpus directory — that is what discovery is
for.

A project's own records are guarded by its own pre-commit hook running
`cairn adr check` and `cairn arch check`. That is where "the hook misses
`--no-verify`" belongs, and it is not this repository.

## License

Copyright (C) 2026 Robert Heim

`AGPL-3.0-or-later`: free software under the GNU Affero General Public
License as published by the Free Software Foundation, either version 3 of
the License or (at your option) any later version. The full text is in
[`LICENSE`](LICENSE).
