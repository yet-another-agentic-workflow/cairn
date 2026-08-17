# cairn task

Where one task sits, and the three rules that put it there. `path` and
`check` only read — the roadmap, the files git tracks, and every branch
and working tree; `new` writes two files, `organize` writes one `git mv`
per task, and `accept` makes the whole `review → done` transition and
folds it into the commit that did the work. Installation and the shape of
the tool are in [`../README.md`](../README.md).

| Command                   | Answers                                     |
| ------------------------- | ------------------------------------------- |
| `cairn task new`          | "Which id is free, and write the task."     |
| `cairn task path <ID>`    | "Where is that task's directory?"           |
| `cairn task organize`     | "Put every task in the tier its status implies." |
| `cairn task check`        | "Does anything break any of the rules?"     |
| `cairn task accept <ID>`  | "This task is reviewed: finish it."         |

## The three rules

> Reference a task by its id, never by its path.

> A task sits in the tier its status implies, and the move rides the
> commit that changed the status.

> An id is claimed once, across every branch and every working tree.

A task moves between tiers twice in its life — into the working set when
it is prepared, into the archive when it is accepted — and its id never
changes. A path reference is stale the moment the task moves, and it was
never navigation to begin with: the ones this repository had were
repository-absolute and clickable in no editor.

The rules themselves, the three tiers and why they are not one folder per
status are in [`doc/roadmap/00-RULES.md`](../../doc/roadmap/00-RULES.md).

## task new

```sh
bin/cairn task new --type F --slug allocate-ids --title "Allocate ids"
bin/cairn task new --type F --slug allocate-ids --title "Allocate ids" \
    --dry-run
```

```text
F073: next free F; 4 branches and 4 working trees claim 129 ids
  doc/roadmap/tasks/backlog/<id>-<slug>/00-meta.yml        13 fields empty
  doc/roadmap/tasks/backlog/<id>-<slug>/10-description.md  5 sections
next: fill them; doc/roadmap/skills/task-create.md says what each means
```

`--type` is a kind letter as `schema.yml` declares it — `F` feature, `T`
todo, `B` bug, `D` documentation, `U` unclear — and one it does not
declare is refused rather than invented. `--slug` is lower case words
and digits joined by single hyphens, refused before anything is read.

`--dry-run` prints the same block with `would create` on the two paths
and writes nothing. That is the honest read of the allocation: it
exercises the whole sweep and prints the id the next task will get.

### Where the id comes from

Three worktrees are driven in parallel here, and they share one `.git`.
An id chosen by listing the directory you happen to be standing in
collides with one chosen next door, and the collision is invisible until
the branches meet. So the sweep reads **four kinds of source**:

```text
every working tree's doc/roadmap/tasks/**    on disk
every local branch no worktree holds         from its commit
every remote-tracking ref                    from its commit
```

The working-tree scan is not an optimisation, it is the only source that
finds a task **created and not yet committed** — which is exactly the
window a collision opens in.

The counts in the first line are printed for one reason: they are how a
reader tells a full sweep from one that only saw this checkout. A sweep
of the whole repository costs about 25 ms.

**A branch checked out somewhere is read from that working tree and not
from its commit.** Forced rather than preferred — see the finding below.

### One past the highest, never a gap

The next id is one past the highest of that kind, and not the lowest
unused number. An id is permanent identity: re-using one left free by a
directory that was renamed or removed makes that id mean two different
tasks in the history, and `git log --follow` walks from one into the
other. There are no gaps today; the rule is written down before the day
there is one. Three digits, as every id here is — past `999` the format
widens rather than an id being re-used.

### Every field that needs judgement arrives empty

The field order and the five headings come out of `schema.yml`, so this
tool carries no second copy of the shape and refuses rather than writing
half a file when the schema does not declare it.

```yaml
id: F073
title: "Allocate ids"
status: backlog
epic:
milestone:
abstract:
components: []
depends_on: []
impact:
confidence:
ease:
ICE:
evidence_confidence:
consistency:
created: 2026-08-17
ai_confidence:
ai_confidence_reason:
```

`[]` where the declared type is a `list<…>`, nothing otherwise. Four
values the command knows; thirteen it does not, and it invents none of
them — a default score is indistinguishable from a judged one, and
`ai_confidence: 5` on a task nobody has examined defeats the only
purpose that field has. What each field means is in
[`task-create`](../../doc/roadmap/skills/task-create.md).

The description is the title, then the five headings, each with nothing
under it.

### What it does not do

It writes two files and stops: no `git add`, because this tool stays out
of the maintainer's index and two new files show up in `git status` on
their own. It writes no `milestone:`, because placing a task means
writing the milestone's `tasks:` order in the same breath, which is
`task place`. And it does not refuse while an unrelated duplicate
stands — creating a task must not be blocked by a defect it has nothing
to do with.

A directory that is already there is refused rather than written into:
two tasks in one directory is the collision this command exists to
prevent.

`new` takes no `--roadmap`, for `organize`'s reason: it writes this
repository's tree and reads this repository's refs.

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

Three kinds of finding, one line each on stdout and what to do about each
on stderr:

```text
frontend/lib/notes/presentation/note_editor/note_editor_screen.dart:552: F048 named by path
doc/roadmap/tasks/<id>-<slug>: done, belongs in doc/roadmap/tasks/archive/
F073: claimed as F073-alpha (agent-one, working tree) and F073-beta (refs/heads/two, branch)
1 path reference. Name the task by its id; 'bin/cairn task path <ID>'
resolves one. See doc/roadmap/00-RULES.md.
1 task out of place. 'bin/cairn task organize' moves them, in the commit
that changed the status.
1 duplicate id. An id is permanent identity: rename one directory, and
'bin/cairn task new' allocates a free id against every branch. See
doc/roadmap/00-RULES.md.
```

Exit codes: `0` nothing found, `2` findings, `1` the check could not run.
`2` rather than `1` because a finding is an answer — the same reason
`roadmap next` returns it when it has nothing to recommend.

The second kind is what makes the hook block a commit mid-edit: a status
flipped to `done` without the move is exactly the tree the tiers exist to
prevent, and the message names the command that fixes it.

### The duplicate finding leads with the id

The other two lead with a path. This one cannot: there is no single path
to name, and the rule this repository runs on is that a task is named by
its id. It reports the same sweep `new` allocates against, less the
remote-tracking refs — nobody here can rename a directory inside someone
else's push, so reporting it would be a finding with no fix.

One line per id, and **one claimant per directory name**, not per source.
A committed task is claimed by every working tree and every branch that
carries it; here that is eight sources for one directory, and listing all
of them buries the one name that is the odd one out. Of the sources
holding a name, a working tree is the one named, because that is where
the directory can be renamed.

The board is the other half of this. A duplicate used to be dropped from
the model with a warning on stderr, so the second task was on no board at
all; now both are listed and marked. See
[`roadmap.md`](roadmap.md#a-duplicate-is-two-marked-lines).

### Why a checked-out branch is read from its working tree

Because otherwise the finding would outlive its fix. An agent clearing a
collision renames its task directory; if the sweep read that branch from
its last commit, the finding would still stand — and it would block the
very commit that clears it. Reading the working tree makes the fix
committable, and it is the more truthful answer anyway: the working tree
is what that branch commits next.

A slug renamed on one branch and not on another does read as a duplicate,
and correctly — `schema.yml` says a slug should stay stable after
creation. `git commit --no-verify` is the escape, as for every other
finding.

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

The duplicate half reads every working tree and every local branch, which
is the one question this repository's own checkout cannot answer. It adds
about 25 ms to a check that already walks every tracked file.

## task accept

```sh
bin/cairn task accept F060            # done, archived, amended
bin/cairn task accept F060 --dry-run  # the same plan, nothing written
```

Accepting a reviewed task is three edits in two places: the status in
`00-meta.yml`, the directory into `tasks/archive/`, and both onto the
commit that did the work. The status edit is the one that gets
forgotten, and by the time it is noticed the branch has usually been
merged — which costs an interactive rebase plus a `git reset --hard`
across the other worktrees, with the care not to lose work that implies.

```text
$ bin/cairn task accept F060
F060: review -> done
  3 commits ahead of main; amending the tip 2cce4b5 "the tip subject"
  doc/roadmap/tasks/<id>-<slug> -> doc/roadmap/tasks/archive/<id>-<slug>
amended 9f21ab0
next: git -C {keepclone}/keepclone merge --ff-only keepclone-agent1
```

`--dry-run` prints the same block with `would amend`, no `amended` line,
and nothing written. It is the honest rehearsal, because deciding the
transition reads and the writing is one function.

### Why an amend, and not a commit

Two constraints meet here:

```yaml
status_lives_in_00-meta.yml: >-
  one source of truth. Deriving it from commit footers was rejected:
  git log is an event store, status is state, and a rebase rewrites
  events.
no_status-only_commit: >-
  a commit that changes one line of YAML makes the log unreadable.
```

Both hold at once because **the commit being changed has not reached
`main` yet**. Amending it is what the maintainer does by hand today,
only deterministic — and the second precondition below is what keeps it
to a commit nobody else has.

The amend runs the hooks, `.githooks/pre-commit` among them. A guard
that the amended commit would fail is a guard worth hearing from, so
there is no `--no-verify`.

### What it refuses

Three preconditions, and the absence of a branch. Every one is answered
before the first write, which is what makes "a refusal leaves the
repository exactly as it found it" a property of the order rather than
of a rollback:

```text
F060 is ready, not review
the tip commit is already reachable from main
the working tree holds uncommitted changes
   M frontend/lib/notes/presentation/note_editor/note_editor_screen.dart
  ?? scratch.txt
HEAD is detached; there is no branch to merge
```

Every reason that applies is reported, not the first — one round trip
instead of three. They go to **stderr**, and stdout stays empty: this
command's stdout is the record of a transition, and a refusal is not
one. Exit code `2`, for `check`'s reason: a script has to be able to
tell "not acceptable yet" from "git is missing".

The unclean-tree rule counts an untracked file too. An amend folds in
whatever is staged, so the only tree in which what it folds in is known
is an empty one.

A detached head is a refusal rather than an error because the tree is
otherwise fine: there is simply no branch to name in the merge line.

### The merge is printed, never run

`main` lives in its own worktree here, and a branch checked out in one
worktree cannot be merged from another — so the line names the directory
that holds `main`, read a moment earlier:

```text
next: git -C {keepclone}/keepclone merge --ff-only keepclone-agent1
```

When no worktree holds `main`, the bare `git merge --ff-only <branch>`
is printed instead. When the branch is behind `main`, `--ff-only` would
refuse, so the rebase that makes it work is printed above it. A printed
command that would fail is worse than none.

Nothing here pushes.

### The footer is a cross-check, never a source

When no commit ahead of `main` carries `Closes <ID>`, this warns on
stderr and proceeds:

```text
no commit ahead of main carries 'Closes F060'.
The footer is a cross-check; check you are on the right branch.
```

Every commit on the branch, not the tip alone: a task may land as two
commits with the footer on the first, and reading the tip alone would
warn about a branch that is correct. A cross-check that blocked would be
a second source of truth, which is the thing being avoided.

### When the amend fails

The status edit and the rename are left staged, and the command says so:

```text
the status edit and the move are staged; the amend did not run.
Finish it with: git commit --amend --no-edit
```

Rolling back would mean untested code running after something already
went wrong. The partial state is the one the maintainer builds by hand
anyway, and one command finishes it.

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
├── ids.py      what an id is, sweep(), next_free(), conflicts()
├── new.py      allocate(), render_meta(), render_description(), create()
├── paths.py    task_directory(), path_references(), and the exemption
├── tiers.py    tier_for_status(), tier_of(), misplaced(), organize()
├── status.py   set_status(), and why it is a line edit
├── accept.py   branch_state(), refusals(), plan(), perform()
├── hook.py     install_hook(), and the git config it reads
└── cli.py      add_group(), the handlers, and this group's exit codes
```

`path_references` is a pure function over a root, a list of files and
the prefix, so the matching rules are tested against a fixture tree with
no git and no repository involved. Only `cli.py` knows that the file
list comes from git and that the prefix comes from the roadmap's
default root.

`ids.py` is the module that owns what a task id looks like — `paths.py`
imports `TASK_ID` from it rather than the other way round, because
allocating an id is the harder half of recognising one. It keeps the
split too: `sweep` is the only reader, and `next_free` and `conflicts`
are functions of the claims it returns, so both rules are tested against
a list of `Claim` with no git repository at all. The tasks directory
arrives as an argument, exactly as `path_references`'s prefix does.

`new.py` keeps it again. `render_meta` and `render_description` are
functions of the schema and four values, `allocate` is a function of a
sweep and a schema, and `create` is the only thing that touches disk.
`allocate` is handed both reads rather than doing them, because the two
roots involved are different — the repository's for the sweep, the
roadmap's for the schema — and a function taking both would be a
function of nothing.

The schema itself is read by `roadmap/schema.py`, beside the loader,
because `schema.yml` is a roadmap file. Each accessor names the key it
wanted when the schema does not declare it, so a restructured schema
cannot break the derivation silently.

`tiers.py` keeps the same split. `tier_for_status`, `tier_of` and
`misplaced` take a status or a loaded roadmap and answer with data, so
the tier table is tested without a git repository; only `organize`
touches disk, and it delegates the rename to `repository.move_tracked`.

`accept.py` keeps it again, and it is where the split pays most.
`branch_state` is the only git reader; `refusals`, `plan` and
`next_commands` are functions of the `BranchState` it returns, so every
precondition and the printed merge line are tested against a fixture
with no repository at all. `perform` is the only writer, and it calls
`organize` for the move rather than inventing a second path that moves a
task directory.

`perform`'s order is forced rather than chosen: `organize` derives a
task's destination from the status **as loaded**, so a roadmap read
before the edit still sees `review`, decides the task is in its tier and
moves nothing. The status has to be on disk and the roadmap re-read
before the move — and `git mv` stages the rename of an index entry that
still holds the old content, so the edit needs its own `git add`
afterwards.

`status.py` is separate because it is a different kind of thing: the
first function here that writes a roadmap file's *content*. `accept`
writes a transition; `set_status` writes a field, as a line edit. A
PyYAML round trip would reflow every `>-` block scalar, lose the field
order the file was written in, and touch twenty lines to change one. It
refuses rather than guessing when a file does not hold exactly one
top-level `status:` line.

`TaskError` gets a module of its own rather than living in the module
that raises it, as `RoadmapError` does: two modules raise this one, and
neither is the other's owner.

## Tests

```sh
python3 -m unittest discover -s bin/tests
```

`test_task.py` drives `path` and `misplaced` against a roadmap in a
temporary directory, the scan against a fixture tree, and `organize`,
`install_hook` and `accept`'s `perform` against a temporary `git init`
repository — never against this one, whose `.git/config` the
maintainer's worktrees share and whose task directories a sweep would
really move.

`sweep` gets a repository of its own with worktrees of its own, for the
same reason twice over: it reads every working tree the maintainer has
open, so a test that wrote into one would reach work in progress. The
fixture builds what the property needs — a second worktree with an
uncommitted task directory, a checked-out branch whose directory was
renamed but not committed, a detached worktree, a branch nobody holds,
and a worktree deleted from disk without being pruned.

`accept` is why no test drives the CLI on a path that writes: the
command takes no `--roadmap`, on purpose, so a test that ran it would
accept a real task. `new` inherits that, and it is why the CLI is
exercised only on the paths that refuse or rehearse — an unknown type, a
slug that is not one, and `--dry-run`, which is asserted to leave the
working tree exactly as it found it. Every write is exercised through
`create` and `perform` against temporary trees, including the amend a
hook refuses — which is what proves the edit and the rename are left
staged.

The three checks that do read this repository read only: no tracked file
names a task by its path, no task sits outside its tier, and no id is
claimed twice anywhere.
