# cairn task

Where one task sits, and the two rules that put it there. `path` and
`check` only read — the roadmap, and the files git tracks; `organize` is
the one command in this tool that writes, and it writes one `git mv` per
task. Installation and the shape of the tool are in
[`../README.md`](../README.md).

| Command                   | Answers                                     |
| ------------------------- | ------------------------------------------- |
| `cairn task path <ID>`    | "Where is that task's directory?"           |
| `cairn task organize`     | "Put every task in the tier its status implies." |
| `cairn task check`        | "Does anything break either rule?"          |

## The two rules

> Reference a task by its id, never by its path.

> A task sits in the tier its status implies, and the move rides the
> commit that changed the status.

A task moves between tiers twice in its life — into the working set when
it is prepared, into the archive when it is accepted — and its id never
changes. A path reference is stale the moment the task moves, and it was
never navigation to begin with: the ones this repository had were
repository-absolute and clickable in no editor.

The rules themselves, the three tiers and why they are not one folder per
status are in [`doc/roadmap/00-RULES.md`](../../doc/roadmap/00-RULES.md).

## task path

```sh
$ bin/cairn task path F048
doc/roadmap/tasks/<id>-<slug>
```

The real answer spells out the tier and the slug; this page prints the
shape, because `check` below would find a real one here — and this file
is not the exempt one.

The directory relative to the repository root, one line, and nothing
else on stdout, so it composes:

```sh
cat "$(bin/cairn task path F048)"/10-description.md
```

The id is matched in upper case, so `f048` resolves. An unknown id is an
error rather than an empty line:

```sh
$ bin/cairn task path F999 ; echo $?
error: no task with id 'F999' in doc/roadmap
1
```

`--roadmap` points at another roadmap directory, as on every `roadmap`
command. A roadmap outside this repository answers with an absolute
path, because a shortened one would resolve somewhere else.

The lookup goes through the roadmap loader, which finds a task by its
`00-meta.yml` wherever it sits. So the answer follows the task through
the tier it is moved into, and nothing here assumes today's layout.

## task organize

```sh
bin/cairn task organize            # every task that is out of place
bin/cairn task organize F059 T021  # only these, in either direction
```

One line per move, and nothing when there is nothing to do:

```text
$ bin/cairn task organize
doc/roadmap/tasks/<id>-<slug> -> doc/roadmap/tasks/archive/<id>-<slug>
$ bin/cairn task organize ; echo $?
nothing to move
0
```

The tier is a function of the status, so `organize` names the invariant
rather than a direction: `backlog → ready` and `ready → backlog` are both
real transitions, and both are the same command. Moving a task already in
its tier does nothing, so re-running it after an interrupted sweep is the
fix rather than a problem.

It moves with `git mv`, which stages both sides. That is what puts the
move and the status edit that caused it in one commit, and what makes
`git log --follow` keep working across the move.

**No precondition on the working tree.** `organize` normally runs on top
of an uncommitted status edit — that is the whole point — so it does not
ask for a clean tree. The command with preconditions is `task accept`,
which is a task of its own.

`organize` takes no `--roadmap`, for `check`'s reason below: it moves
directories in this repository's git index, and a foreign roadmap is not
in it.

## task check

```sh
$ bin/cairn task check ; echo $?
no findings
0
```

Two kinds of finding, one line each on stdout and what to do about each
on stderr:

```text
frontend/lib/notes/presentation/note_editor/note_editor_screen.dart:552: F048 named by path
doc/roadmap/tasks/<id>-<slug>: done, belongs in doc/roadmap/tasks/archive/
1 path reference. Name the task by its id; 'bin/cairn task path <ID>'
resolves one. See doc/roadmap/00-RULES.md.
1 task out of place. 'bin/cairn task organize' moves them, in the commit
that changed the status.
```

Exit codes: `0` nothing found, `2` findings, `1` the check could not run.
`2` rather than `1` because a finding is an answer — the same reason
`roadmap next` returns it when it has nothing to recommend.

The second kind is what makes the hook block a commit mid-edit: a status
flipped to `done` without the move is exactly the tree the tiers exist to
prevent, and the message names the command that fixes it.

### What counts as a path reference

The task directory, an optional tier, then an id: a kind letter and a
number. Three shapes that exist in this repository are deliberately not
findings:

| Shape                              | Why not                        |
| ---------------------------------- | ------------------------------ |
| the task directory, or a tier, named on its own | it is a directory, not a task |
| `<id>-<slug>/`, `<task>/00-meta.yml` | a placeholder, in the skills   |
| a real path inside an archived task | history, frozen by where it sits |

Requiring an id after the prefix excludes the first two without an
exception list. The third is the archive tier being skipped whole.

The id pattern is broader than the kinds `schema.yml` defines today, so
a sixth kind needs no change here. A false positive would be a path
under the task directory naming something that is not a task, which
cannot exist.

### The archive is the boundary, not a list

A finished task is a record: its plan quotes what `task path` answered
that day, its log quotes a grep transcript. Rewriting one to satisfy the
rule would falsify it. So the scan stops at `tasks/archive/`, and history
is frozen by where it sits rather than by being named in `paths.py` —
which is what keeps the exemption list at one entry as more tasks record
output.

A **living** task is scanned like any other file, including the one being
worked on right now. A task that has to record output containing a real
path writes the placeholder form, `doc/roadmap/tasks/<id>-<slug>/`, or
names the task by its id; anything else trips the hook on the next
commit.

### The one exemption

`doc/roadmap/00-RULES.md` is exempt, by name, in `paths.py`. It carries
the rule, and a rule has to be able to show what it forbids.

The list stays at one entry. A document that needs to show the wrong
shape writes the placeholder form instead — which is what this page and
`../README.md` do, and why neither trips the check.

### What it reads

`git ls-files`, so the scan sees what the repository holds rather than
what the working tree happens to contain — `frontend/build/` holds
copies of the very comments being scanned. A staged file is in that
list, which is what makes the hook catch a new file on its first commit.

A file that does not decode as UTF-8 is skipped, and so is one git lists
that the working tree no longer holds. Neither can carry a finding.

`check` takes no `--roadmap`: it enforces this repository's convention,
and the prefix another roadmap would vary is the thing being enforced.

The tier half reads the roadmap through the same loader `path` uses, and
compares each task's directory with the tier its status implies. It is
the same question `organize` answers by repairing it.

## The hook

```sh
bin/cairn task check --install-hook
```

Sets `core.hooksPath` to `.githooks/`, where the tracked `pre-commit`
runs the check. It is idempotent, and refuses when the setting already
points somewhere else rather than overwriting another guard. The setting
is local to the repository: a hooks path set globally is left alone, and
overridden here.

Turning it on is per clone because that setting is git config rather
than repository content. The hook script is tracked so that it is
reviewed and versioned like any other file.

`bin/tests/test_task.py` runs both halves of the check over this
repository as a test, for the routes the hook misses: `--no-verify`, and
a clone where nobody ran the install line.

## Structure

```text
bin/cairn_lib/task/
├── errors.py   TaskError, which the modules here raise
├── paths.py    task_directory(), path_references(), and the exemption
├── tiers.py    tier_for_status(), tier_of(), misplaced(), organize()
├── hook.py     install_hook(), and the git config it reads
└── cli.py      add_group(), the handlers, and this group's exit code
```

`path_references` is a pure function over a root, a list of files and
the prefix, so the matching rules are tested against a fixture tree with
no git and no repository involved. Only `cli.py` knows that the file
list comes from git and that the prefix comes from the roadmap's
default root.

`tiers.py` keeps the same split. `tier_for_status`, `tier_of` and
`misplaced` take a status or a loaded roadmap and answer with data, so
the tier table is tested without a git repository; only `organize`
touches disk, and it delegates the rename to `repository.move_tracked` —
the one function in this tool that writes.

`TaskError` gets a module of its own rather than living in the module
that raises it, as `RoadmapError` does: two modules raise this one, and
neither is the other's owner.

## Tests

```sh
python3 -m unittest discover -s bin/tests
```

`test_task.py` drives `path` and `misplaced` against a roadmap in a
temporary directory, the scan against a fixture tree, and `organize` and
`install_hook` against a temporary `git init` repository — never against
this one, whose `.git/config` the maintainer's worktrees share and whose
task directories a sweep would really move.

The two checks that do read this repository read only: no tracked file
names a task by its path, and no task sits outside its tier.
