# roady task

Where one task sits, and the four rules that put it there. `path` and
`check` only read — the roadmap, the files the working tree holds, and
every branch and working tree; `new` writes two files and commits them,
`organize` stages one `git mv` per task and commits nothing, `place`
writes the milestone and its order together and commits what it
changed, `ready`, `start` and `review` each move one task to a status
and commit it in the store, and `accept` makes the whole `review →
done` transition — a commit of its own in the store, after landing the
branch, or alone where `main` already holds the work. Every one of
those writers says what its commit carried and what it left
uncommitted — see [It says what it carried, and what it
left](#it-says-what-it-carried-and-what-it-left).
Installation and the shape of the tool are in
[`../../README.md`](../../README.md).
The overview above this reference is [the toolbox](../toolbox.md).

| Command                   | Answers                                     |
| ------------------------- | ------------------------------------------- |
| `roady task new`          | "Which id is free, and write the task."     |
| `roady task path <ID>`    | "Where is that task's directory?"           |
| `roady task touching <path>` | "Who else is already in this code?"      |
| `roady task deriving <ID>` | "What came out of this record?"            |
| `roady task organize`     | "Put every task in the tier its status implies." |
| `roady task place <ID>`   | "Which milestone, and where in its order?"  |
| `roady task check`        | "Does anything break any of the rules?"     |
| `roady task ready <ID>`   | "This task is prepared: record it."          |
| `roady task start <ID>`   | "This task is being worked: say so."         |
| `roady task review <ID>`  | "This task is worked: put it up for review." |
| `roady task accept <ID>`  | "This task is reviewed: finish it."         |

## The four rules

> Reference a task by its id, never by its path.

> A task sits in the tier its status implies, and the move rides the
> commit that changed the status.

> An id is claimed once, across every branch and every working tree.

> A task's milestone and its place in that milestone's order are one
> decision, written together.

A task moves between tiers twice in its life — into the working set when
it is prepared, into the archive when it is accepted — and its id never
changes. A path reference is stale the moment the task moves, and it was
never navigation to begin with: the ones this repository had were
repository-absolute and clickable in no editor.

The rules themselves, the three tiers and why they are not one folder per
status are in the store's own `00-RULES.md`.

## task new

```sh
bin/roady task new --type F --slug allocate-ids --title "Allocate ids"
bin/roady task new --type F --slug allocate-ids --title "Allocate ids" \
    --dry-run
```

```text
F073: next free F; 4 branches and 4 working trees claim 129 ids
  doc/roadmap/tasks/backlog/<id>-<slug>/00-meta.yml        13 fields empty
  doc/roadmap/tasks/backlog/<id>-<slug>/10-description.md  5 sections
next: fill them; the task-create skill says what each means: roady skills path task-create
F073: backlog
  git -C doc/roadmap commit -- tasks/backlog/<id>-<slug> tasks/<id>-<slug> tasks/archive/<id>-<slug>
doc/roadmap: committed 9f21ab0
  carried 00-meta.yml, 10-description.md
  left nothing
  00-meta.yml, once filled: roady task place F073 commits it when it changes the milestone,
    roady task ready F073 otherwise
  10-description.md, once filled: roady task ready F073 commits it
```

The last two lines are what commits the next edit to each file, and the
two answers differ on purpose. The fields ride `task place`, which
writes the task's `00-meta.yml` when it writes a milestone into it — so
`task-create` places last, after the scores. The description waits for
the maintainer's read, which `task ready` records; until then a
modified description is the review gate, not a forgotten write. A task
left in no milestone has its fields committed by `task ready` too.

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
the branches meet. So the sweep reads **three kinds of source**:

```text
every working tree's <store>/tasks/**    on disk
every local branch no worktree holds     from its commit
every remote-tracking ref                from its commit
```

**Of the store's repository, never of the worked one.** An id is claimed
by whichever repository the tasks are committed to, and a store is
usually a sibling with a git of its own — so the branches and working
trees swept are the store's. Where a store sits inside the repository
being worked on the two are the same directory and nothing differs.
Asking the worked repository's git about a path outside it is not merely
the wrong answer, it is refused:

```text
fatal: '../roadmap/tasks': is outside repository at '.../cairn'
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
[`task-create`](../../skills/task-create.md).

The description is the title, then the five headings, each with nothing
under it.

### What it does not do

It writes two files, commits them in the store — limited to the task's
own directory, as every transition is — and stops. It writes no
`milestone:`, because placing a task means
writing the milestone's `tasks:` order in the same breath, which is
`task place`. And it does not refuse while an unrelated duplicate
stands — creating a task must not be blocked by a defect it has nothing
to do with.

A directory that is already there is refused rather than written into:
two tasks in one directory is the collision this command exists to
prevent.

`--roadmap` names the store it allocates in and writes to, as on every
command; the sweep is then that store's repository's.

## task path

```sh
$ bin/roady task path F048
doc/roadmap/tasks/<id>-<slug>
```

The real answer spells out the tier and the slug; this page prints the
shape, because `check` below would find a real one here — and this file
is not the exempt one.

The directory, one line, and nothing else on stdout, so it composes:

```sh
cat "$(bin/roady task path F048)"/10-description.md
```

Relative to the repository root where the store is inside it, absolute
where it is not — which is the usual arrangement, a store being a
sibling. The distinction matters because of where the caller stands: a
relative answer composes only from the root, and an agent working in
`frontend/` is not at the root.

The id is matched in upper case, so `f048` resolves. An unknown id is an
error rather than an empty line:

```sh
$ bin/roady task path F999 ; echo $?
error: no task with id 'F999' in doc/roadmap
1
```

`--roadmap` points at another store, as on every command, and may stand
before the group as well: `roady --roadmap ../roadmap task path F048`.
A roadmap outside this repository answers with an absolute
path, because a shortened one would resolve somewhere else. The
comparison is made on a normalised path: a store declared `../roadmap`
arrives with the checkout still in it, and stripping the root off that
lexically would produce `../roadmap/...` — which reads like the
repository's own and resolves from nowhere but the root.

The lookup goes through the roadmap loader, which finds a task by its
`00-meta.yml` wherever it sits. So the answer follows the task through
the tier it is moved into, and nothing here assumes today's layout.

### An aged plan, on stderr

When the task is `ready` and its `30-plan.md` was last committed before
a task it `depends_on` had one of its own records committed, this says
so — on stderr, after the path:

```sh
$ bin/roady task path F013
doc/roadmap/tasks/<id>-<slug>
warning: F013: plan older than F026's 50-result.md, 2026-08-12T09:14:03+02:00 < 2026-08-20T17:02:11+02:00
```

**stdout is exactly one line, aged or not.** Every skill composes
`cat "$(bin/roady task path F013)"/30-plan.md`, and a second line on
stdout would break all of them; the exit code is `0` either way. A
caller folding stderr into stdout with `2>&1` is the one that would
catch the warning, and nothing here does.

This is where the warning has to be. An executor is handed an id and
resolves it with this command; it never runs `roady roadmap next`, so a
warning living only there would not be read on the day it mattered.

What the finding means, why the date is a commit date and why only
`depends_on` is walked are in
[`roadmap.md`](roadmap.md#an-aged-plan) — the same check, reported in
the three places a task is picked up. Where git cannot be asked this
command says **nothing**: its job is to print a path, and `next` and
`status` are where an unavailable check is worth a line.

## task touching

```sh
$ bin/roady task touching frontend/lib/notes
frontend/lib/notes
  F055  backlog  Persist the notes order in the account settings
```

Who else is already in this code. Every unfinished task is read — its
description and its plan — and the path-like tokens in that text are
matched against the query. A task naming a path the query could reach
comes back, with the tokens that brought it in.

A `touches:` field was weighed and rejected. It would be empty for every
task written before it, which is all of them; it would be only as true
as the last edit; and it would ask the author of a plan to write down
something the plan already says three times. The scan needs no backfill
and is honest today, and where it is wrong it over-returns — which costs
a read rather than hiding a collision.

A final task is not scanned: what is done, cancelled or deprecated is
not work anybody is in the middle of.

Several paths in one call, because the store is read once however many
are asked about:

```sh
bin/roady task touching frontend/lib/notes backend/src --json
```

```json
{"paths": [{"path": "frontend/lib/notes",
            "tasks": [{"id": "F055", "status": "backlog",
                       "title": "Persist the notes order",
                       "path": "tasks/backlog/F055-notes-order",
                       "matched": ["frontend/lib/notes/**"]}]},
           {"path": "backend/src", "tasks": []}]}
```

**This is the seam.** `bin/cairn context <path>` prints this answer as
its `tasks` section by running this command — a command rather than an
import, because the two tools ship separately and a project may adopt
either alone. cairn passes `--roadmap`, so the store the project
declares is the store its questions are answered from, and a cairn that
cannot run roady prints its other four sections with a warning.

## task deriving

```sh
$ bin/roady task deriving P001
F066  done  Query the decisions: what binds this path
```

What came out of a decision or a principle. Only the forward half of
that edge is ever written down — the task carries `derives_from: [P001]`
in its `00-meta.yml` and the record carries nothing — so the reverse is
a question about the work records, and it is answered from the same
direction.

Tasks come back in id order, duplicates included: an id claimed twice is
a finding `check` reports rather than something to hide here. The
lookup ignores case on both sides.

`--json` prints `{"tasks": [{"id", "status", "title"}]}`, which is what
`bin/cairn adr graph <id>` reads to print the tasks beside the edges it
computes itself.

## task organize

```sh
bin/roady task organize            # every task that is out of place
bin/roady task organize F059 T021  # only these, in either direction
```

One line per move, then one `left` line per move git still shows, and
nothing when there is nothing to do:

```text
$ bin/roady task organize
doc/roadmap/tasks/backlog/<id>-<slug> -> doc/roadmap/tasks/<id>-<slug>
doc/roadmap/tasks/<id>-<slug> -> doc/roadmap/tasks/archive/<id>-<slug>
  left tasks/<id>-<slug>/: roady task start F059 commits it
  left tasks/archive/<id>-<slug>/: no roady command commits it; git -C doc/roadmap commit -- tasks/<id>-<slug> tasks/archive/<id>-<slug>
$ bin/roady task organize ; echo $?
nothing to move
0
```

**It commits nothing, and says what will.** The move is staged, and it
rides the task's next transition — whichever it is, by the task's
status: `backlog` → `task ready`, `ready` and `blocked` → `task start`,
`in-progress` → `task review`, `review` → `task accept`. Every
transition commits the task's directory in every tier, so both sides of
the move go in that one commit. A task in a final status has no next
transition — a hand-finished task moved into `archive/` — so its line
says no roady command commits it and prints the pathspec commit that
would: both sides, or the destination alone for a task no commit ever
held, whose source git does not know.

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

**Nor on git having heard of the task.** `git mv` refuses a source it
holds nothing of — `fatal: source directory is empty` — and a task
written this session is exactly that, so the move is preceded by an
unconditional `git add --intent-to-add`. On a tracked path that does
nothing, and on a tracked one with an uncommitted edit it leaves the
index holding the old content: the edit stays unstaged and the move
still shows as a rename.

`--roadmap` names the store whose directories it moves; the moves are
staged in that store's git, which is the only git they were ever in.

## task place

```sh
bin/roady task place F014 --milestone v2 --after F026
bin/roady task place F014 --first          # reorder inside v2
bin/roady task place F014 --milestone none # out of the plan
```

A task's milestone is one line in its `00-meta.yml`; its position is one
line in that milestone's `tasks:` list. Editing one by hand leaves the
other behind, and the two files then disagree silently — a task naming
`v2` that `v2` does not list is invisible to the milestone's sequence and
present on the board.

```text
$ bin/roady task place F014 --milestone v2 --after F026
F014: v1 -> v2, after F026
  doc/roadmap/milestones/v1-make-it-usable/meta.yml  F014 removed
  doc/roadmap/milestones/v2-checklists/meta.yml      F014 after F026
  doc/roadmap/tasks/<id>-<slug>/00-meta.yml          milestone: v2
  git -C doc/roadmap commit -- milestones/v1-make-it-usable/meta.yml milestones/v2-checklists/meta.yml tasks/<id>-<slug>/00-meta.yml
doc/roadmap: committed 9f21ab0
  carried 00-meta.yml, milestones/v1-make-it-usable/meta.yml, milestones/v2-checklists/meta.yml
  left nothing
```

One line per file, and the commit it will run, printed before the
writing, as `accept` does: the block stands whether every write lands
or not. Then the commit, and what it carried and left — see [It says
what it carried, and what it left](#it-says-what-it-carried-and-what-it-left).

### A milestone without a position is refused

```text
$ bin/roady task place F014 --milestone v2 ; echo $?
no position given; a milestone without a place in its order is half the
decision, and the half that outranks every score
  --after <ID>
  --before <ID>
  --first
  --last
2
```

The `tasks:` list exists because the order outranks `ICE` — it is where
the plan overrides the score — so assigning a milestone without deciding
the position skips the more important half, and it is the half most
easily skipped because nothing prompts for it. A default of "append"
would be that skip made invisible, and `--last` is one word away.

`--milestone` is optional, and a position flag alone reorders the task
inside the milestone it already names. Reordering is the same decision,
and re-typing the milestone to make it invites a typo that moves a task
silently. A task naming no milestone, with no `--milestone`, is refused.

`--milestone none` takes the task out of the plan: the field is cleared
and the id comes out of the list, and a position flag alongside it is
refused because there is no order left to place it in. A milestone the
roadmap does not have is refused, never created.

### Every write is a line edit

The same reason `set_status` has, twice over: `v0`'s `tasks:` list
carries six section comments — *"# the daily toil, in the order it stops
hurting"* — which are the record of why the order is what it is, and a
PyYAML round trip would delete them without a word while reflowing every
`>-` block scalar.

```text
--after F026    insert directly below the "  - F026" line
--before F026   insert directly above the "  - F026" line
--first         insert directly above the first entry
--last          insert directly below the last entry
```

**Anchored on an entry, never on the `tasks:` key.** That is what keeps a
section comment attached to the block it labels: a leading comment stays
above what `--first` inserts, and `--after F026` lands above a comment
that follows F026, which is the comment for the next section. Indentation
is copied from the entry the insertion is anchored to. An empty list has
no entry to anchor on, so every unanchored position means the same thing
there, and an anchored one is refused.

Removing an id deletes that one line and nothing around it. A comment
left labelling a section that is now empty is the maintainer's to tidy; a
tool that guessed which comments belong to which entry would be the YAML
round trip by another route.

### The order of the writes

The list it leaves, the list it joins, then the field. Every refusal is
answered and every new text composed before the first file is written, so
an anchor the target list does not carry is a refusal rather than a
half-finished move.

The field goes last on purpose. After the first write alone the task
still names the milestone that no longer lists it; after the second it
names the old one while the new one lists it. **Both are findings the
check below reports**, so a write that fails part-way leaves a tree the
hook refuses rather than one that looks correct. Nothing rolls back, for
`accept`'s reason: code running after something already went wrong is
code nobody has run.

### It commits what it changed

One commit in the store, as the store's identity, limited to the files
the placement changed — the list it leaves, the list it joins, and the
task's `00-meta.yml` when the milestone changes:

```text
chore(roadmap): place F014

Title of F014
```

A reorder inside one milestone is that one list. `--milestone none` is
the list the task leaves and the field. A placement that changes no
file's content — a task put where it already is, or `--milestone none`
for a task in no milestone — commits nothing and says so, exit `0`:

```text
nothing to commit; F014 is already placed there and its files are unchanged
```

With an uncommitted edit to the task, or to a list it would have
written, the sentence stops before "unchanged" and `left` lines name
each file — see [It says what it carried, and what it
left](#it-says-what-it-carried-and-what-it-left).

**Committed, as `task new` commits its skeleton**, because a milestone
order nobody commits is one no other worktree sees: every session that
created a task used to end with the order modified in the shared store
and no command to commit it. `place` is not part of the review gate. It
writes the task's `00-meta.yml` only when the milestone changes, so a
reorder never commits a preparer's edits, and the description and the
plan still ride `task ready` alone. Its `left` line reads the task's
directory as well as the files it wrote, so whatever of the task it did
not commit is named, with the transition that will.

**Only what it changed.** `plan` rewrites the list a task joins even
when the text comes out identical, so the files are compared before
the write; a list the placement leaves as it was is not committed, even
where it holds somebody's uncommitted edit. A list it does change is
committed whole — an uncommitted hand edit to the same list rides along
under this task's message, which the `carried` line names and `git
show` in the store shows. With every `place` committing, such an edit
can only be a hand edit.

**A transition never carries a milestone list.** It would sweep the
shared list in under an unrelated task's message, so `place` is the one
command that commits one.

`--roadmap` names the store whose files it edits and commits. It has no
`--dry-run`, as `ready` and `review` have none: the block it prints
before writing names every file and the commit, and a placement is
undone by placing again.

## task check

```sh
$ bin/roady task check ; echo $?
store: {keepclone}/roadmap
no findings
0
```

The first line is stderr's: the store it read, absolute, before
anything else. A clean board reads as success whichever board it was,
so the answer says which. stdout is unchanged — `no findings`, exactly.

Four kinds of finding, one line each on stdout and what to do about each
on stderr:

```text
frontend/lib/notes/presentation/note_editor/note_editor_screen.dart:552: F048 named by path
doc/roadmap/tasks/<id>-<slug>: done, belongs in doc/roadmap/tasks/archive/
F073: claimed as F073-alpha (agent-one, working tree) and F073-beta (refs/heads/two, branch)
T006: names v1; v1 does not list it
1 path reference. Name the task by its id; 'bin/roady task path <ID>'
resolves one. See doc/roadmap/00-RULES.md.
1 task out of place. 'bin/roady task organize' moves them, in the commit
that changed the status.
1 duplicate id. An id is permanent identity: rename one directory, and
'bin/roady task new' allocates a free id against every branch. See
doc/roadmap/00-RULES.md.
1 milestone disagreement. The milestone and its order are one decision:
'bin/roady task place <ID> --milestone <v> --after <ID>' writes both, and
'--milestone none' takes a task out of the plan.
```

Exit codes: `0` nothing found, `2` findings, `1` the check could not run.
`2` rather than `1` because a finding is an answer — the same reason
`roadmap next` returns it when it has nothing to recommend. A `2` with
a stderr line beginning `error:` is uv's, not a finding, and one after
a `usage:` line is a usage mistake
([the README](../../README.md#exit-codes)).

The second kind is what makes the hook block a commit mid-edit: a status
flipped to `done` without the move is exactly the tree the tiers exist to
prevent, and the message names the command that fixes it.

### One task, or a few

```sh
$ bin/roady task check F048 F073 ; echo $?
```

Ids limit the answer to the findings about those tasks, and only those
decide the exit code: another task's finding standing alone is `0`. The
whole board is still read — a duplicate is a fact about two directories
— and an id the store does not hold is an error (`1`), as for `path`.
`--install-hook` takes none.

### From inside the store

`check` runs there too. The tier, duplicate and milestone halves read
only the store; the path-reference half reads a working tree, and a
store is not one, so it is skipped and stderr says `path references not
scanned`. Scanning the store's own files instead would be a rule nobody
has checked them against — a plan quotes paths.

### Two findings lead with the id

The first two lead with a path; the last two cannot. A duplicate has no
single path to name, and a disagreement is two files at once — so both
lead with the id, which is the rule this repository runs on anyway.

The duplicate half reports the same sweep `new` allocates against, less
the remote-tracking refs — nobody here can rename a directory inside
someone else's push, so reporting it would be a finding with no fix.

One line per duplicate id, and **one claimant per directory name**, not
per source.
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

Every file the working tree holds is scanned, whether git has been
told about it or not — the reference an agent wrote a minute ago is
the one worth catching, and waiting for it to be staged reports it a
commit late. What git ignores is not scanned, and neither is a path
the index still holds that the tree has lost.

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

The prefix it looks for is the store as a file in this repository would
spell it — the declared `../roadmap/tasks`, not the absolute path —
measured from where the store was read from. The files are the same in
every worktree of the repository, so the prefix is too: a worktree
inside the checkout scans for what the main checkout scans for, and a
hook cannot pass in one what it stops in the other. `--roadmap` names
the store whose rules are read, and nothing else: the files scanned stay
the working tree's, and the prefix is still spelled from where the
repository declares its store, so `--roadmap /abs/roadmap` scans for
`../roadmap/tasks` wherever the configuration says `../roadmap`. A store
declared by its absolute path is looked for by that path.

In a pre-commit hook git exports `GIT_INDEX_FILE`: `.git/index`,
relative, in the main worktree; the worktree's own index, absolute, in
a linked one; an absolute `next-index-*.lock` for `commit -- <paths>`
in either. A linked worktree gets `GIT_DIR` as well; the main one does
not. The scan keeps them, because that is the tree and the index being
committed; every other git call drops them and `GIT_WORK_TREE`, or the
duplicate sweep would be answered by the worked repository and miss a
duplicate on a store branch.

The tier half reads the roadmap through the same loader `path` uses, and
compares each task's directory with the tier its status implies. It is
the same question `organize` answers by repairing it.

The duplicate half reads every working tree and every local branch, which
is the one question this repository's own checkout cannot answer. It adds
about 25 ms to a check that already walks every file the tree holds.

The milestone half reads the roadmap the tier half already loaded, and
reports both directions: a task naming a milestone that does not list it,
and a milestone listing a task that names another, or none, or no task at
all. One defect can show as two lines — a task moved in its own file
alone is missing from one list and still in another — and that is two
files to repair. There is no exception for a terminal status: `milestone:
v1` on a deprecated task claims a plan that does not contain it, and git
history keeps the record of where it once sat.

### A repository git finds only through its variables is not supported

A bare git directory with a separate work tree — the "dotfiles" layout,
`GIT_DIR=~/.dotfiles GIT_WORK_TREE=~` — holding its store inside fails
with `rev-parse --show-toplevel … not a git repository`, whether the
variables came from the shell or from a hook: every git call but the
scan drops them and names its tree by `-C` alone, and `-C` cannot find
that git. Kept so on purpose: a variable inherited by a call meant for
the store answers it from the repository being committed, with no error
to notice, and one rule for every call — its tree named by `-C` and
nothing else — has no caller that can get it wrong. Dropping them for
the store's calls alone would mean telling a store call from a
worked-repository one at every caller, a flag threaded through
`transition.py` and `landing.py`. Nothing in either stands in the way
of that now; it is a change of its own, should the layout ever matter.

## The transition commands

```sh
bin/roady task ready F060    # what task-prepare ends in
bin/roady task start F060    # what task-execute begins with
bin/roady task review F060   # what task-execute ends in
```

Every skill but `task-review`, which writes nothing, ends in a status
change, and every status change is the same three steps: the status
in `00-meta.yml`, the directory into the tier that
status implies, and both committed in the store. `task new` commits what
it has just written, `ready`, `start` and `review` move a task on, and
`accept` is the same transition with preconditions and a richer
message. One function, with the status varying.

Before this, only accepting was a command and the rest were prose in a
skill — and prose does not stage a directory. A task arrived in the
store untracked, so the next `task organize` failed with `fatal: source
directory is empty`, and the log and the result an execution wrote
reached the archive in no commit at all.

### `start` is the one that refuses, by status and by tier

`ready` and `review` move a task from whatever status it has. `start`
moves one that is `ready`, `review` (sent back with findings),
`blocked` (its blocker gone) or `in-progress` already (a session
resumed), and refuses every other, on stderr with exit `2` and nothing
written:

```text
$ bin/roady task start F060
F060 is backlog, not ready
  its plan has not been read; the maintainer records that first: roady task ready F060
```

**Not from `backlog`, though the store's own table allows the arrow.** A
plan is committed by the maintainer's read, which is `task ready`;
`start` commits the directory, so from `backlog` it would commit a plan
nobody has read. Starting a finished task — `done`, `cancelled`,
`deprecated` — is refused because it is finished.

**The directory is read as well as the status.** The status is one line
anybody can edit, and the tier is the other witness to where a task
stands. A directory still in `backlog/` gets the backlog's refusal
whatever its status says, and one in `archive/` a finished task's — so
`start` never moves a directory out of either:

```text
$ bin/roady task start F060
F060 is in-progress, but still in backlog/
  its plan has not been read; the maintainer records that first: roady task ready F060
```

It reads no working tree, cuts no branch and checks no `depends_on`:
`task-execute` still cuts the branch, and whether the work a task waits
on is done is that skill's contract.

### A directory out of its tier moves even when the status does not

A status set by hand and never moved — `in-progress` left in
`backlog/` — is what the pre-commit hook's `task check` refuses every
code commit over. A transition to the status the task already has
still moves its directory and commits both sides. **`task ready` is the
repair**: it moves the directory into the working set, and it is the
read the backlog was waiting for; `start` then has nothing to move, and
the hook has nothing more to say about the task. `review` repairs the
same way, sharing the step. `start` refuses the shape instead, as
above. A task already in its tier is not moved, and a status already in
place is not rewritten.

### The commit is limited to one task, and that is load-bearing

One store is worked by every worktree at once. Staging a task's own
directory is not enough, because `git commit` writes **the index**, not
what you staged:

```text
agent A          store index          agent B
git add T001 ──▶ [T001]
                 [T001,T002] ◀─────── git add T002
git commit ────▶ commits BOTH
                                      git commit → "nothing to commit"
```

T002 lands under a message about T001, and B is told it wrote nothing.
So every step is limited by pathspec — `git add -- <paths>` then `git
commit -- <paths>` — and what another agent has staged stays staged.

Two details that took a working tree to find:

- **The staging step is for untracked files only.** A pathspec commit
  ignores them, and an execution's log and result are untracked until
  this runs. It stages only paths that are *on disk*, because `git add`
  refuses a pathspec matching nothing — which is what the source of a
  move is, once `git mv` has happened.
- **The commit names the task's directory in every tier**, moving or
  not. Naming only the destination of a move leaves the deletion
  behind, and the task is then in two tiers at once — which `task
  check` reports as an id two directories claim. The tiers it is not
  moving between matter too: `task organize` stages a move and commits
  nothing, and a later transition that named only the tier the task is
  in now committed the new side alone, leaving the deletion staged and
  the store's `HEAD` holding the task twice while `task check`, which
  reads the checked-out tree, said nothing. A path git has nothing to
  record for is dropped: `git commit` refuses a pathspec naming nothing
  it knows, and a tier the task was never in is exactly that. `git
  status` answers which those are, and a path it says nothing about
  could not have carried anything into the commit anyway.

### Nothing to commit is an answer

```text
$ bin/roady task ready F060
nothing to commit; F060 is already ready and its files are unchanged
```

Exit zero, nothing written. Re-running a transition after the
maintainer has asked for a round of edits is ordinary, and so is running
one twice. The check is whether *these paths* have anything to commit,
not whether the status already reads the target — a task can be `review`
already and still have uncommitted records beside it.

### It says what git it runs

These write a repository the maintainer is not standing in, so the
command that does it is printed:

```text
$ bin/roady task ready F060
F060: backlog -> ready
  tasks/backlog/<id>-<slug> -> tasks/<id>-<slug>
  git -C ../keepclone-roadmap commit -- tasks/backlog/… tasks/… tasks/archive/…
../keepclone-roadmap: committed 9f21ab0
  carried 00-meta.yml, 10-description.md, 30-plan.md
  left nothing
```

A tool that edits somebody else's checkout without saying so is one
nobody can check.

### It says what it carried, and what it left

Under the commit line, two halves, on every write to the store — `new`,
`place`, `ready`, `start`, `review` and both ways of `accept`:

```yaml
carried: the files the commit changed under the paths the command
         wrote — a file in the task's directory by its name there, once
         even when the commit moved it; anything else, a milestone
         list, by its path in the store. A name the commit deleted
         reads "gone.md (deleted)"
left:    "left nothing", or one line per file git status still shows
         under those paths or in the task's directory in any tier, and
         what commits it
```

**The task's directory, not only what was written.** `place` commits
less than the directory — `00-meta.yml` only when the milestone changes,
the description never — so a session ending in it leaves a filled
description behind, and the line has to say so rather than `left
nothing`:

```text
  left tasks/backlog/<id>-<slug>/10-description.md: roady task ready <ID> commits it
```

**A deletion is named as one.** A bare name reads as a file the commit
holds. Both sides of a move are one name and not a deletion; a rename
inside the directory reads as git's `--no-renames` reports it, the old
name deleted and the new one carried. A dry run's `would carry` marks
a file that is no longer on disk the same way.

**Read back from git after the write, never from what the command meant
to write.** A line built from the intent prints the same whether the
staging worked or not — and a staging that did not work is the one
thing it is there to show. Read back, it agrees with `git status` in
the store by construction.

**Always printed, `left nothing` included**: a line that is sometimes
absent cannot be told from a roady that never prints it, or from a
check that did not run. A write with nothing to commit prints its one
sentence instead, which says both halves — but only when git shows
nothing left under the task's directory and the paths it would have
written. Where it shows something, the sentence drops "its files are
unchanged" and the `left` lines follow:

```text
nothing to commit; F014 is already placed there
  left tasks/<id>-<slug>/00-meta.yml: roady task start F014 commits it
```

A transition never prints that shape: it commits the task's whole
directory, so it takes whatever a `left` line would name. `place`,
committing less, does.

**What commits a left file is the task's next transition**, by its
status — every transition commits the task's whole directory:

```yaml
backlog:           roady task ready <ID>
ready, blocked:    roady task start <ID>
in-progress:       roady task review <ID>
review:            roady task accept <ID>
done, cancelled,
deprecated:        none
```

Where there is none — a finished task, or a file outside the task's
directory, which no transition carries — the line says so, and names
the commit that would:

```text
  left tasks/archive/<id>-<slug>/: no roady command commits it; git -C ../keepclone-roadmap commit -- tasks/<id>-<slug> tasks/archive/<id>-<slug>
```

That commit names the sides of a move git shows anything under, as a
transition's own commit does: a task no commit ever held has no source
git knows, and `git commit` refuses a pathspec naming nothing it knows —
so its line names the destination alone, and runs as printed.

A file git ignores in a task's directory — an artifact a task keeps out
of the store on purpose — is neither carried nor left, and not named:
`git status` does not show it either. Everything goes to stdout; stderr
and the exit codes are as they were.

## task accept

```sh
bin/roady task accept F060           # done, archived, committed
bin/roady task accept F060 --dry-run # the same plan, nothing written
```

Accepting a reviewed task finishes it in both repositories: the status
in `00-meta.yml`, the directory into `tasks/archive/`, both committed in
the store — and the branch landed on `main`. The status edit is the one
that gets forgotten, and by the time it is noticed the branch has
usually been merged, which costs an interactive rebase plus a
`git reset --hard` across the other worktrees.

```text
$ bin/roady task accept F060
F060: review -> done
  3 commits ahead of main; the tip is 2cce4b5 "the tip subject"
  tasks/<id>-<slug> -> tasks/archive/<id>-<slug>
  committing that in ../keepclone-roadmap, as roady
  recording keepclone@d6c4c3d
  git -C {keepclone}/keepclone merge --ff-only fix/F060-slug
  git -C {keepclone}/roadmap commit -- tasks/… tasks/archive/… tasks/backlog/…
  git -C {keepclone}/agent1 switch agent1
  git -C {keepclone}/agent1 merge --ff-only main
  git -C {keepclone}/agent1 branch --delete fix/F060-slug
../keepclone-roadmap: committed 9f21ab0
  carried 00-meta.yml, 10-description.md, 30-plan.md, 40-log.md, 50-result.md
  left nothing
agent1 is now level with main
```

`--dry-run` prints the same block, lists the same commands, and runs
none of them. In place of the commit it prints what the store commit
would carry, read from the store's git the same way:

```text
  would carry 00-meta.yml, 10-description.md, 30-plan.md, 40-log.md, 50-result.md
```

That is the question to ask before accepting — did the log and the
result, and the plan as the execution corrected it, make it into the
store — answered without a trip to the store.

### Run from inside the store

`accept` reads the branch of the worktree that did the work, so a store
is not a place it can run:

```text
error: 'task accept' reads a working tree, and /…/roadmap is a store
rather than one. Run it from the worktree holding the work; roady will
not name a checkout on your behalf, because a project is worked by
several at once.
```

`check --install-hook` refuses the same way, for the same reason, and
says it: `'task check --install-hook' configures a working tree's git`.
They are the only two in this group that do; `check` itself, `path`,
`new`, `organize`, `place`, `ready`, `start`, `review`, `touching` and
`deriving` all answer from a store.

Both refuse, too, where `--roadmap` names a store from a directory in no
repository at all. The store's parent would be a guess at the
repository, and only `path`, `touching` and `deriving` — what cairn
asks, all of them reads — are given it; `check` there skips its path
scan as it does in a store.

**The refusal does not name a checkout to use instead**, and that is
deliberate. Three to five worktrees share one store, and any checkout a
stored path named would be the wrong one for every agent but a single
one — silently, because there would be no error to notice.

### Landing the branch

Four moves, and every one of them is a pointer going forward:

```yaml
merge:  main fast-forwards onto the task's branch
record: the store commits the status and the archive
home:   the worktree returns to the branch it lives on
drop:   the merged branch is deleted
```

**A worktree has a home branch.** Several checkouts of one repository
each sit on a branch of their own — `agent1` in `…/agent1` — and
`task-execute` cuts the task's branch from `main` inside one of them.
Accepting puts that worktree back, both because it is where the
maintainer left it and because a branch cannot be deleted while it is
checked out. The home branch is the one named after the directory, and
`main` where there is no such branch, which is the plain checkout.

**Every move is checked before any of them runs**, and a no is a
refusal naming the command that would fix it:

```text
F060 is ready, not review
the branch is behind main by 2
  it cannot fast-forward onto main, and this command only ever moves a
  pointer forward; rebase it first: git rebase main
'agent1' would not fast-forward onto fix/F060-slug
  it carries commits fix/F060-slug does not; rebase or merge it
  yourself, then accept again
```

**Not a rebase, deliberately.** A rebase can conflict, and a tool that
stops halfway through one has left the maintainer holding a working
tree they did not ask for. Fast-forward or refuse.

**`main` is a branch like any other.** Where a worktree holds it the
merge runs *there*; where nothing holds it, git refuses to check it out
from here, so the ref is moved by fetching the repository into itself —
`git fetch . <branch>:main`, which refuses a non-fast-forward exactly as
`--ff-only` does.

### The order is the recovery plan

Two repositories and no transaction between them, so a failure halfway
is a real state rather than one to pretend away:

```yaml
work on main, task still review: a stale board. Accepting again with
                                 --sha naming the commit fixes it —
                                 see "Work main already holds".
task done, work never merged:    a board that lies, and nothing later
                                 notices.
```

So the merge goes first and the store follows it, and putting the
worktree back — which changes nothing either repository records — goes
last. Nothing is rolled back, because nothing here can be: what is left
is printed as the commands that finish it, on stderr, and the exit code
is 1.

**One arrangement reverses that.** Where the store is a directory
*inside* the repository being worked, its commit lands on the branch
being merged — so it is made first, or the branch carries a commit
`main` does not and `git branch --delete` rightly refuses it.

### Work main already holds

```sh
bin/roady task accept F060 --sha keepclone@d6c4c3d
```

The branch reached `main` first — merged by hand, or by an accept that
stopped after its merge — so there is nothing left to land, and the
landing path refuses: `the tip commit is already reachable from main`.
Its detail line names `--sha`, because that is what takes this path.

**When `HEAD` has nothing ahead of `main` and `--sha` is given**, accept
writes the store and nothing else: the status, the archive move, and
the same commit message a landing accept writes, `Work:` and `Closes`
included. Nothing is merged, no branch is switched or deleted, and the
worktree is left as it was — a task branch that still exists stays.

```text
$ bin/roady task accept F060 --sha keepclone@d6c4c3d
F060: review -> done
  ../keepclone-roadmap/tasks/<id>-<slug> -> ../keepclone-roadmap/tasks/archive/<id>-<slug>
  git -C ../keepclone-roadmap commit -- tasks/<id>-<slug> tasks/archive/<id>-<slug> tasks/backlog/<id>-<slug>
  recording keepclone@d6c4c3d
  main already holds the work: nothing merged, no branch switched or deleted
../keepclone-roadmap: committed 9f21ab0
  carried 00-meta.yml, 10-description.md, 30-plan.md, 40-log.md, 50-result.md
  left nothing
```

**The work is checked, not asserted.** Each `--sha` reads as
`<repo>@<commit>`, split at the last `@` that does not open git's own
`@{…}` — so a repository whose directory holds an `@` still reads, and
`keepclone@HEAD@{1}` is refused for its revision rather than read as a
repository called `keepclone@HEAD`. At least one entry has to name the
repository accepting runs in — by the name a landing accept records,
the directory holding its git directory — and every one that does has
to resolve to a commit `main` contains. That repository is the only one
that can be asked; an entry naming another is recorded as typed, as
`--sha` always is.

**This repository's commit is named by its hash.** What is recorded is
what was typed, not a resolved hash, so what is typed has to keep
naming the same commit: `main`, `HEAD~1` or a tag resolve today to a
commit `main` holds, and next week to another. The revision has to be
a hex hash of at least seven characters, in either case, that the
resolved commit's hash begins with — a branch called `abcdef1`, or an
annotated tag's own hash, resolves to a commit it does not begin.

```text
$ bin/roady task accept F060 --sha keepclone@main
keepclone@main does not name a commit of keepclone by its hash
  a branch, a tag or HEAD names another commit once it moves, and the record keeps what was typed; name the commit by its hash, 7 characters or more: --sha keepclone@<hash>
```

It refuses, exit `2` and nothing written in either repository: a task
not in `review`; an entry with no `@`; no entry naming this repository;
one of this repository not named by its hash; one naming a commit that
does not resolve here — a tree or a blob's hash included; one naming a
commit `main` does not hold. **It does not refuse** an unclean tree, a
detached `HEAD`, a branch behind `main`, or any of the landing's
refusals about the home branch: those exist because landing switches
and merges in the working tree, and this path does neither.

The footer cross-check reads the commits of this repository that
`--sha` named — and, for a merge commit, every commit it brought in
(`<commit>^1..<commit>`), because the merge's own message is git's and
the footer is on the work it merged, as landing reads every commit
ahead — and warns on stderr when none carries `Closes <ID>`. Here it is
the one check that catches a typo naming an unrelated commit `main`
happens to hold. `--dry-run` prints the same, and what the store
commit would carry, and writes nothing.

From a branch that is *behind* `main` with commits of its own — what a
squash or a cherry-pick onto `main` leaves — `HEAD` is not level with
`main`, so the landing path answers, and its refusal of a branch behind
`main` carries a second detail line pointing here: record the commit
`main` holds from a branch level with it.

A store *inside* the worked repository is not solved here: the commit
lands on whatever branch that checkout holds, as `ready` and `review`
already do, and on a task branch already merged that is a commit `main`
lacks. cairn and keepclone keep sibling stores.

### The whole task directory rides the commit

By the time a task is accepted it is more than its metadata. The
execution wrote `40-log.md` and `50-result.md`, and may have corrected
`30-plan.md`; none of that is committed yet, because the store is a
repository the maintainer was not standing in.

`git mv` renames the *index entries* it finds and carries everything
else on disk, so a directory staged file-by-file archives the plan as
it started and leaves the log and the result untracked in their new
home. Accepting therefore stages the destination directory, not the
status file — and commits the task's directory in every tier, so a move
`task organize` staged earlier goes with it. Nothing has to be
committed in the store first, which is the point: `accept` is the only
command the maintainer runs. The `carried` line under the commit names
every file it took, and `--dry-run` names them beforehand.

### Why a commit in the store, and not an amend

It used to amend the commit that did the work, and it cannot any more:

```yaml
status_lives_in_00-meta.yml: >-
  one source of truth. Deriving it from commit footers was rejected:
  git log is an event store, status is state, and a rebase rewrites
  events.
the_store_is_a_repository_of_its_own: >-
  the commit that did the work is in another one. There is nothing here
  to fold the transition into, and reaching into a second repository's
  history to amend it would be worse than a commit of its own.
```

So the transition is one commit in the store, made **as roady** — the
identity in `roady.yml`, never the maintainer's, because the maintainer
did not write it. What joins it to the work is the sha it records.

**It is taken from the branch, not typed.** The tip is on the line the
command has already printed, and asking for it again as `--sha` made
the maintainer copy a hash off their own screen. The repository is
named by its git directory rather than by the working tree, so several
worktrees of one repository record one name and not `agent1@d6c4c3d`.

Naming any replaces that default entirely, which is what a change
spanning two repositories needs:

```sh
bin/roady task accept F060 --sha keepclone@d6c4c3d --sha cairn@50b4c5c
```

Each one is recorded in the store's commit message as
`Work: keepclone@d6c4c3d, cairn@50b4c5c`.

The commit runs the store's hooks. A guard the transition would fail is
a guard worth hearing from, so there is no `--no-verify`.

### One change, two repositories

A change that touches the product and the tools is one commit in each,
each self-contained and each able to build:

```yaml
the primary repository: the one carrying most of the change. It takes
                        the footer — "Closes F060"
the others:             name the id in the body without a keyword, so a
                        footer scan finds exactly one
the store:              roady writes it, recording the branch tip — or
                        every sha given as --sha, where there are two
```

Rejected: a single "meta commit" referencing the others, which nothing
can verify; and deriving status from footers across repositories, which
is the event-store mistake above with more repositories to make it in.

### What it refuses

Six preconditions, answered before the first write — which is what makes
"a refusal leaves both repositories exactly as it found them" a property
of the order rather than of a rollback:

```text
F060 is ready, not review
the tip commit is already reachable from main
  if main already holds the work, name its commit to record it: --sha <repo>@<hash>
the working tree holds uncommitted changes
   M frontend/lib/notes/presentation/note_editor/note_editor_screen.dart
  ?? scratch.txt
HEAD is detached; there is no branch to merge
the branch is behind main by 2
  it cannot fast-forward onto main, and this command only ever moves a pointer forward; rebase it first: git rebase main
  if main already holds the work another way — squashed or cherry-picked — record that commit from a branch level with main: --sha <repo>@<hash>
no branch 'agent1' to return agent1 to
'agent1' is checked out in {keepclone}/agent2
'agent1' would not fast-forward onto fix/F060-slug
```

Every reason that applies is reported, not the first — one round trip
instead of three. They go to **stderr**, and stdout stays empty: this
command's stdout is the record of a transition, and a refusal is not
one. Exit code `2`, for `check`'s reason: a script has to be able to
tell "not acceptable yet" from "git is missing". A `2` with a stderr
line beginning `error:` is uv's, not a refusal, and one after a
`usage:` line is a usage mistake
([the README](../../README.md#exit-codes)).

The unclean-tree rule counts an untracked file too, and it is about the
worked repository rather than the store: a tree with changes in it is
one where "the tip commit is the work" cannot be checked.

A detached head is a refusal rather than an error because the tree is
otherwise fine: there is simply no branch to merge.

These are the landing's. Accepting work `main` already holds checks
the task and the `--sha` entries instead, and none of these — see
"Work main already holds" above.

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

### When a step fails

Everything that already ran stands, and everything left is printed as
the command that does it:

```text
what is left to do:
  git -C {keepclone}/roadmap commit -- tasks/… tasks/archive/…
  git -C {keepclone}/agent1 switch agent1
```

Rolling back would mean untested code running after something already
went wrong. The partial state is the one the maintainer builds by hand
anyway, and one command finishes it.

## The hook

```sh
bin/roady task check --install-hook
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
bin/roady_lib/task/
├── errors.py    TaskError, which the modules here raise
├── refusal.py   Refusal, which accept and place both answer with
├── ids.py       what an id is, sweep(), next_free(), conflicts()
├── new.py       allocate(), render_meta(), render_description(), create()
├── paths.py     task_directory(), path_references(), and the exemption
├── tiers.py     tier_for_status(), tier_of(), misplaced(), organize()
├── fields.py    set_field(), set_status(), and why it is a line edit
├── milestone_list.py  insert(), remove(), entries() over a tasks: block
├── placement.py refusals(), plan(), perform(), disagreements()
├── transition.py plan(), perform(), start_refusals(), message(),
│                next_command(), tier_directories()
├── carried.py   account(), would_carry(): what a write carried and left
├── accept.py    branch_state(), refusals(), plan(), perform(), land()
├── landing.py   read(), refusals(), and the git steps a landing runs
├── merged.py    read(), refusals(), plan(), perform() for work main holds
├── hook.py      install_hook(), and the git config it reads
└── cli.py       add_group(), the handlers, and this group's exit codes
```

`path_references` is a pure function over a root, a list of files and
the prefix, so the matching rules are tested against a fixture tree with
no git and no repository involved. Only `cli.py` knows that the file
list comes from git and that the prefix comes from the roadmap's
default root.

`path` reads the roadmap twice, and that is deliberate rather than
overlooked: `paths.py` owns the lookup and answers with a string, while
only the model can say what a task depends on. Reshaping
`task_directory` to take a loaded roadmap would move the lookup's error
into `cli.py` to save a walk of a directory the command has already
been asked about.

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
touches disk, and it delegates the rename to `repository.move_path`.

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

`merged.py` is the other way of accepting, kept out of `accept.py`
because it shares the store's write and nothing of the branch reading.
`read` is its one git reader — the `--sha` entries naming this
repository, resolved, asked whether `main` holds them, and read with
the commits a merge brought in; `refusals`
and `plan` are functions of what it returns, tested with no git; and
`perform` writes the store through `transition.perform` with the
message `accept.recorded_message` writes for a landing too. It never
reads `landing.py`.

`carried.py` is the account every writer prints, and it keeps the split
the hardest: it reads nothing. `cli.py` asks `repository.py` what the
commit holds and what `git status` still shows — `committed_files`,
`uncommitted_files`, `files_under` for a dry run — and `account`,
`left_by_a_move` and `would_carry` turn the readings into names and
into the command that commits each left file, so the classification is
tested with no git. `place`'s commit is in `cli.py` too, after
`placement.perform`, as `new`'s is after `create`: `placement.py` stays
the planner and the writer of files, with no git in it.

`fields.py` is separate because it is a different kind of thing: the
first function here that writes a roadmap file's *content*. `accept`
writes a transition; `set_field` writes one top-level scalar, as a line
edit. A PyYAML round trip would reflow every `>-` block scalar, lose the
field order the file was written in, and touch twenty lines to change
one. It refuses rather than guessing when a file does not hold exactly
one top-level line for that key. `set_status` is the named wrapper
`accept` calls; the module is called `fields.py` rather than `status.py`
because a module named for one field that writes another is a name that
lies.

`placement.py` keeps `accept.py`'s split, with one difference that
matters. `refusals` is a function of the loaded roadmap; `plan` reads the
files and returns the text each one is to hold; `perform` writes what
`plan` decided. Composing every text before writing any of them is what
turns an anchor the list does not carry into a refusal rather than a
half-finished move — `milestone_list.py` is `str -> str` and touches no
disk, so it can fail before anything is written. `disagreements` is a
function of the loaded roadmap, so the check is tested against fixtures
rather than against this repository.

`TaskError` and `Refusal` each get a module of their own rather than
living in the module that raises one, as `RoadmapError` does: two
modules use each of them, and neither is the other's owner.

## Tests

```sh
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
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

`accept` is why no test drives the CLI on a path that writes against
the fixture project: run there, it would accept a fixture task in this
repository. `new` and `place` inherit that, and it is why the CLI is
exercised there only on the paths that refuse or rehearse — an unknown type,
a slug that is not one, a milestone with no position, and `--dry-run`,
which is asserted to leave the working tree exactly as it found it. Every
write is exercised through `create`, `perform` and `place`'s `plan`
against temporary trees, including the commit a hook refuses — which is
what proves the edit and the rename are left staged.

`milestone_list.py` needs no tree at all: the anchor rules, the
indentation it copies and the comments it must not move are asserted
against literal YAML, as `path_references` and `refusals` already are.

The four checks that do read this repository read only: no file here
names a task by its path, no task sits outside its tier, no id is claimed
twice anywhere, and no task and milestone contradict each other.
