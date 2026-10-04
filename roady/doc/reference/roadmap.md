# roady roadmap

Questions about the backlog the store holds. The group derives its
answers and never writes a roadmap file; `overview` writes only to
`gen/`. Installation and the shape of the tool are in
[`../../README.md`](../../README.md).
The overview above this reference is [the toolbox](../toolbox.md).

| Command                  | Answers                                     |
| ------------------------ | ------------------------------------------- |
| `roady roadmap next`     | "What should I work on next?"               |
| `roady roadmap status`   | "Where does every task stand?" (a line each)|
| `roady roadmap overview` | "What is on the board?" (`gen/tasks.csv`)   |
| `roady roadmap search`   | "Which tasks say this?" (a line each)       |
| `roady roadmap store`    | "Where are the records?"                    |

```sh
bin/roady roadmap --help
bin/roady roadmap <command> --roadmap path/to/roadmap
bin/roady --roadmap path/to/roadmap roadmap <command>
```

`--roadmap` names the store, on every command and in any position. The
named store's own `roady.yml` supplies its `overview`.

Every command reads the roadmap through the same loader, so they agree on
what a task is, which status it has, and which inconsistencies are worth
reporting.

## roadmap next

```sh
bin/roady roadmap next
bin/roady roadmap next --json
```

Prints the highest ranked task that nothing is blocking, why it won, and
which roadmap skill to run on it:

```text
Recommended next task:

Task:
B001-pull-cursor-past-an-unseen-record

Title:
Stop pull from advancing a cursor past an unseen record

Status:
ready

Milestone:
v1 (make it usable)

Reason:
Highest ranked ready task in milestone v1 (make it usable), with every
dependency satisfied. [task 1 of 34 in the milestone list, ICE 560]

Suggested action:
task-execute

Path:
tasks/B001-pull-cursor-past-an-unseen-record
```

`--json` prints the same recommendation for a caller that has to parse
it. `task` is `null` when nothing can be recommended:

```json
{
  "task": "B001-pull-cursor-past-an-unseen-record",
  "id": "B001",
  "title": "Stop pull from advancing a cursor past an unseen record",
  "status": "ready",
  "milestone": "v1",
  "epic": "E01",
  "ICE": 560.0,
  "path": "tasks/B001-pull-cursor-past-an-unseen-record",
  "recommended_action": "task-execute",
  "reason": "Highest ranked ready task in milestone v1 ...",
  "skipped": [],
  "aged": [],
  "warnings": []
}
```

`aged` carries the fields rather than the line, so a caller compares the
two dates itself; [below](#an-aged-plan) says what it means and when it
is filled.

Exit codes: `0` the command succeeded, `1` the roadmap could not be read
or the output not written, `2` `next` has nothing it can recommend right
now. The launcher's own failures are not answers: a `2` that uv returns
comes with a stderr line beginning `error:`, which roady prints only
with `1`, and `env` exits `127` when uv is not on the PATH. Nor is a
usage mistake, which also exits `2`, after a `usage:` line
([the README](../../README.md#exit-codes)).

### How it ranks

`00-meta.yml` is the source of truth throughout; a task's directory says
nothing about its status, and a status outside the vocabulary in
`schema.yml` is reported under `Warnings:`.

Tasks in `done`, `cancelled` or `deprecated` are ignored. The rest are
ordered by, strongest signal first:

1. **Milestone order** — milestone lifecycle status first (`ready` before
   `backlog`), then id, so `v2` precedes `v10`. Tasks with no milestone
   rank after every planned task.
2. **Task status** — `ready`, `review`, `in-progress`, `backlog`,
   `blocked`.
3. **Position in the milestone's `tasks:` list.**
4. **`ICE`, then `impact`** — a task without a score never outranks one
   that has it. Nothing is imputed for a missing field.
5. **Task id**, so that the output is stable.

Dependencies are a filter rather than a signal. A task is skipped while
any `depends_on` target is not `done`, and each skipped task carries its
reason:

```text
Skipped:

F005-labels-under-body-and-inline-picker

Reason:
  depends on F003 (ready), which is not done
  depends on T011 (ready), which is not done
```

Only direct dependencies are examined; a dependency that is itself
waiting on something shows up when its own turn comes.

The milestone signal is only as good as the `tasks:` list it reads.
`v1` lists its tasks in the order they should be executed, so signal 3
carries that sequence and `ICE` only breaks ties among tasks a milestone
does not list. `v2`-`v5` are still in id order, which
means alphabetical order until someone sequences them. Reordering a
milestone's `tasks:` list is what makes the tools follow a deliberate
sequence.

### An aged plan

`ready` means "can immediately be executed". A prepared task then waits
— for a slot, for a dependency, for a maintainer — while other work
lands, and the plan may end up naming a signature that has changed or a
document that has been rewritten. When it does, this block sits directly
under the recommendation:

```text
Aged plan:
  F013: plan older than F026's 50-result.md, 2026-08-12T09:14:03+02:00 < 2026-08-20T17:02:11+02:00
```

Read it as: F013's `30-plan.md` was last committed before F026's
`50-result.md` was, and F013 records `depends_on: [F026]`. Re-read the
plan against what F026 actually landed before executing it.

**The date is when the record was last committed, not when anybody last
meant something by it.** A reformat, or a sweep of `roady task
organize`, touches every task and ages every ready plan in one commit.
That is a warning and the reader judges it — but the first time it
happens it will look like a bug, and it is not.

Which of the neighbour's files moved is named, because the two cases
read differently:

| File                | What happened                                |
| ------------------- | -------------------------------------------- |
| `50-result.md`      | its work landed; the plan predates the result |
| `30-plan.md`        | how it will be done changed                   |
| `10-description.md` | what it is changed — its goal may have moved  |

The newest of the three is the one named. `roady task accept` moves the
whole task directory with `git mv`, so an accepted neighbour carries one
date on all three files; the tie goes to `50-result.md`, which is the
true thing to say about a task that has landed.

**Only `depends_on` is walked.** It is written in exactly one place —
the dependent's own `00-meta.yml` — so one traversal finds both cases
above, and there is no reverse edge to read. A coupling nobody recorded
is a coupling this cannot see, and it does not guess at one: two tasks
in the same code with no edge between them is `roady task touching`'s
question, not this one.

Silence is the normal answer, and nothing here blocks: the exit codes
are what they always were, and `roady task check` — which the pre-commit
hook runs — never reports it. It is also **reported on `roady task path
<ID>`**, on stderr, which is where an executor actually meets it; see
[`task.md`](task.md#task-path).

Where git cannot be asked — a store outside a repository, no git, or a
repository with no commit in it yet — nothing is reported and one
warning joins the `Warnings:` block instead.

### Suggested actions

The action names the skill that moves the task on, as
`roady skills list` prints it: `backlog` → `task-prepare`, `ready` and `in-progress` →
`task-execute`, `blocked` → `task-update`. A task in `review` reports
`human-review`: accepting a task is the maintainer's step and
deliberately has no skill. The judgement before the accept, by a
reviewer who did not write the change, is `task-review`.

## roadmap status

```sh
bin/roady roadmap status [--details] [--sort KEYS] [--quiet]
```

Prints every task as one line — milestone id, task id, status, holder,
title — with nothing else on stdout, so each line of the output is a
task:

```text
v1  D006  ready        -                            Fix code comments that describe behaviour the code lacks
v1  T002  in-progress  agent2:feat/T002-scheduler   Encapsulate the sync scheduler and give the flush preconditions
v1  D001  done         -                            Correct the Argon2id example in the encryption spec
v2  B008  backlog      -                            Sort note titles with accent folding
```

Filtering is `grep`; the command itself only decides what a line says
(`--details`) and what order the lines come in (`--sort`).

```sh
roady roadmap status | grep ' ready '          # everything ready
roady roadmap status | grep '^v1 '             # everything in v1
roady roadmap status | grep '^v1 .* ready '    # both at once
roady roadmap status | awk '{print $3}' | sort | uniq -c   # counts
roady roadmap status | awk '$4 != "-"'         # everything held
```

A task the plan has not placed in a milestone shows `-` in the first
column, and a task nobody is working on shows `-` in the fourth, so
every line has the same five fields.

By default tasks come in the order the plan works through them, on the
same signals `next` ranks by: milestone order, then lifecycle status,
then the milestone's own `tasks:` sequence, then task id. So the top of
the list is what `next` is choosing between, and a milestone that
ordered its `tasks:` deliberately is listed in that order. `--sort`
below asks for another order. Warnings go to stderr; `--quiet`
suppresses them.

### The holder column

The holder says who is working on the task, as
`<worktree directory>:<branch>`. It is derived, never recorded: three
worktrees share one `.git`, the branch convention
`<type>/<TaskID>-<slug>` carries the task id, and git knows which
worktree has each branch checked out. So the board answers "who is on
this?" from `main`, before the work is merged, and there is no claim to
make and none to go stale.

```text
keepclone-agent2:doc/F062-show-who-holds-a-task   a worktree holds it
doc/F013-conflict-copies                          no worktree does
agent1:feat/F013-x,feat/F013-x-2                  two branches
-                                                 nobody
```

A branch holds a task when the task's id stands on its own in the branch
name — bounded by non-alphanumeric characters, case folded — so `F062`
does not claim `feat/F0620-elsewhere`, and `feat/f062-…` does claim
`F062`. Several branches naming one task are all listed, comma-separated
in branch-name order; a leftover branch beside a live one is the case
worth seeing. Every local branch counts whatever the task's status, so a
`done` task whose branch was never deleted still shows it. Remote
branches are not read: `origin/main` trails local `main`, and merged work
would report as held.

The cell is never truncated and never contains a space, so it greps
against a real branch name and `awk` still counts fields:

```sh
roady roadmap status | grep ' F062 '           # who holds this task
roady roadmap status | grep agent2             # what that worktree holds
```

Outside a git repository, or with git unavailable or too old to say
where a branch is checked out, every holder cell is `-` and the reason
is one more warning on stderr — `--quiet` suppresses it like the rest.
The column stays in the output, so a script never has to ask how many
fields today's line has.

### An aged plan is a marked id

A `ready` task whose `30-plan.md` was last committed before a task it
`depends_on` had one of its records committed is marked on the id:

```text
v1  ⚠F013  ready  -  Copy a note into the conflict list
v1  F014   ready  -  Fold the flush precondition into the scheduler
```

What that means, which of the neighbour's files moved and why the date
is a commit date are under [`next`](#an-aged-plan); `roady task path
F013` says it in words, on stderr. Every ready task on the board is
checked here, where `next` checks only the task it recommends.

The glyph is the one this command already uses — the module has one
marker deliberately, because every mark says "this line needs
attention", and a second symbol would be one more thing to learn. So an
id can be marked for three reasons: an aged plan, a duplicate id, or (in
the dependencies column, on the dependency rather than the task) a
prerequisite the plan reaches too late. `grep '⚠'` finds all three, and
the id is never marked twice.

Where git cannot be asked, nothing is marked and one warning goes to
stderr beside the holder column's; `--quiet` suppresses it like the
rest.

### A duplicate is two marked lines

`schema.yml` says a task id must be unique, and two worktrees can still
claim one. When that happens both tasks get a line, the second directly
after the first, and both ids are marked:

```text
v1  ⚠B016  done     -  Read-only editor, keyboard and disabled controls
v1  ⚠B016  backlog  -  Reset the pull cursor on re-enrolment
v1  B017   done     -  Wrap the title and move on to the body
```

The second used to be missing from this list altogether — the loader kept
the first of a pair and said so on stderr, which is not where the board is
read, so the milestone's single slot stood in for two tasks until somebody
noticed. A line each is the fix: a summary line would have left the second
task exactly as invisible.

Marked on both sides, because either line has to be readable on its own.
The glyph sits in front of the id, so `grep B016` still matches. Both
lines carry the same holder, because a holder is derived from a branch
name and a branch names an id rather than a directory.

Ordering never sees a duplicate — the second line is interleaved after
the order is decided — so `next`, `overview` and every `--sort` behave
exactly as they do without one, and `roadmap status | wc -l` is the one
count that changes.

Fixing it is a rename, and `bin/roady task check` reports the same
duplicate as a finding, so the pre-commit hook blocks a commit while it
stands.

### roadmap status --details

`--details` (`-d`) puts two more columns before the title: the
components the task touches, and the tasks it depends on. The title
stays last, so a line is still one task and `grep` still works.

```text
v1  B002  ready    -  frontend          U002        Flush pending snapshots
v1  T005  ready    -  frontend          B004        Route label note writes
v3  F016  backlog  -  frontend          B004,⚠U004  Preserve Keep timestamps
v3  F015  backlog  -  backend,frontend  ⚠U004       Attachments as blobs
```

A task that names no component, or depends on nothing, shows `-` in that
column, so every line has the same seven fields.

`⚠` on a dependency means the plan reaches it only *after* the task that
needs it — work down this list and you arrive at the task with a
prerequisite still open. The marker sits on the id rather than the line,
so a task with several dependencies says which one is out of order.
`F016` above is the shape to look for: `B004` is fine, `U004` is not.

A dependency is marked when it is listed below the task that depends on
it — including when it sits in a later milestone — and also when no task
in the roadmap defines it, or when it ended in `cancelled` or
`deprecated`, since no order of work can make those done. A dependency
that is already `done` is never marked, wherever it is listed.

The marker is one character wide as far as the padding is concerned; a
terminal that renders `⚠` double-width shifts that line's title by one.

```sh
roady roadmap status -d | grep '⚠'             # every ordering problem
roady roadmap status -d | grep ' backend '     # backend-only tasks
```

### roadmap status --sort

`--sort` takes the sort keys, strongest first:

```sh
roady roadmap status --sort milestone,status   # the default
roady roadmap status --sort ice                # most valuable first
roady roadmap status --sort epic,status        # by subject
roady roadmap status -d --sort dependencies    # what can run before what
```

| Key          | Orders by                                          |
| ------------ | -------------------------------------------------- |
| `milestone`  | milestone order; tasks with no milestone last       |
| `status`     | lifecycle order, `review` first and `done` last     |
| `position`   | the milestone's own `tasks:` sequence               |
| `ice`        | ICE, highest first; an unscored task ranks last     |
| `epic`       | epic id; a task with no epic last                   |
| `components` | the components, as one string; a task naming none last |
| `id`         | task id, so `v2` sorts before `v10`                 |

Whatever is asked for, the order ends with `milestone`, `position` and
`id`, so two tasks are never left in an arbitrary order and the listing
is reproducible. That is also why the default, `milestone,status`, gives
exactly the order this command has always printed.

`dependencies` is the one key that is not a comparison. It rearranges
the order the other keys produced so that no task is listed before one
it depends on, and where the dependencies leave a choice the tasks keep
the order they already had — with no other key, the milestone order and
the milestone's own `tasks:` sequence. It is the answer to "in what
order could this actually be worked?", and it reaches across milestones:
a `v3` prerequisite of a `v1` task is listed before that task.

A dependency naming no task constrains nothing, since there is nothing
to place it against. A cycle cannot be ordered at all: the tasks inside
it, and the ones waiting behind it, follow in the order the other keys
gave, with a warning on stderr naming them. The listing is still
complete, and `--quiet` suppresses the warning like any other.

The `⚠` marker is unaffected by `--sort`. It always judges the plan
order — where `milestone,status` puts a task — because a prerequisite
planned too late is a fact about the roadmap, not about the view. So
`grep '⚠'` answers the same under every sort, and under `--sort
dependencies` the marks are what shows why the workable order had to
depart from the plan.

## roadmap overview

```sh
bin/roady roadmap overview [--output FILE] [--quiet]
```

Writes every task — all of `00-meta.yml` plus the full
`10-description.md` — to `gen/tasks.csv`, sorted by lifecycle status and
then by ICE score. It excludes the execution files (prompt, plan, log,
result), which are task memory rather than roadmap data.

Columns are the fields `schema.yml` defines, in schema order, then any
other field a task carries, then the derived `path` and `description`.
Warnings go to stderr and the CSV is still written; `--quiet` suppresses
them.

This command was `bin/task-overview.py` until it moved under `roadmap`.
`roady roadmap task-overview` is kept as an alias for the old name.

## roadmap search

```sh
bin/roady roadmap search trash
bin/roady roadmap search "pull cursor"
bin/roady roadmap search -- --roadmap
```

Every task with a file holding the term, one line each, by id — `T2`
before `T10` — with the id and status columns aligned as `status`
aligns them:

```text
F002  backlog    Empty the trash on a timer
F031  done       Restore a note from the trash
F047  cancelled  Keep a trash can per label
```

and on stderr, first, the store it read:

```text
store: {cairn}/roadmap
```

**Every file of every task, in all three tiers.** The description, the
plan, the log, the result and anything else in the directory, below it
too. A title is one line and an idea already captured is usually
captured under other words; the duplicate most easily missed is a task
that is finished or abandoned, and the status column is what tells it
from a live one. An id two directories claim gives a line for each.

**The term is a fixed string, and case is ignored.** One argument; a
phrase is quoted. `a.b` matches `a.b` and not `axb`, and `(trash)` is
the eight characters typed — the one asking is usually an agent
pasting a phrase, and a pattern language would answer a question it did
not ask. A term of nothing or of whitespace alone is refused, exit `1`,
rather than list every task. A term starting with `-` follows `--`,
which ends the options, so `--roadmap`, if given, goes before it:
`roady roadmap search -- -f`.

**Any run of whitespace is one space**, in the term and in the files
alike, so `"resets the sync cursor"` finds a description that wraps
after `sync`. A file is wrapped at whatever column its writer chose, and
a phrase pasted from one task is looked for in another. It is still a
fixed string: `synccursor` does not find `sync cursor`.

**Case is lowered, not folded.** `ÄNDERUNG` finds `Änderung`, as
`grep -i` would; `STRASSE` does not find `Straße`, and `ß` finds only
`ß`. Folding would make `ß` match every `ss` and `ﬁ` every `fi`, which
is not what "case is ignored" promises.

**A file that is not UTF-8 is searched, and one that cannot be read is
an error.** Undecodable bytes are replaced — a task may carry an
attachment, and it holds no term — but a file or a directory below a
task that cannot be read stops the search, exit `1`, naming it: passing
over it would answer "no task holds it" for a task nobody read.

**No match is an answer**: exit `0`, nothing on stdout, and a second
stderr line saying no task in that store holds the term. The store line
is printed then too, because an empty answer from the wrong board reads
exactly like "no duplicate".

A grep over `gen/tasks.csv` answered the same question worse: the CSV
holds each description as one multi-line cell, so most matching lines
carried no id, and the plans, logs and results were not in it at all.

Nothing is written, and the consistency warnings the loader collects
are `status`'s to print, not this command's. `--roadmap` names another
store as on every command; the command declares no option of its own
beyond the term.

## roadmap store

```sh
bin/roady roadmap store
cat "$(bin/roady roadmap store)/instructions.md"
```

The directory `store:` in `.cairn/roady.yml` names, absolute:

```text
{cairn}/roadmap
```

Resolved, because this one points out of the repository: the declared
`../roadmap` would otherwise be printed with the checkout still in it,
and every path a reader built from it too.

The store is a sibling directory rather than a folder in the checkout —
single and shared, so several worktrees of one project see one board.
That is what makes the path unguessable from inside a checkout, and this
command is the answer. The workflow (`instructions.md`), the board's own
rules (`00-RULES.md`) and the schema every record is read against all
live there, so a document that needs one of them says which file, and
this says where.

**Every worktree prints the same store**, wherever it sits. A declared
`../roadmap` leaves the checkout, so it is read from the same place in
the main worktree — the one git lists first from every worktree — and a
worktree Claude Code puts inside the checkout prints
`{cairn}/roadmap` like the main checkout does, not a
`.claude/worktrees/roadmap` that is not there. A store declared inside
the checkout is each worktree's own copy and is printed as such.

`--roadmap` overrides which store, as on every command; printing the one
you just named is how a script checks it resolves.

### Run from inside the store

Every command in this group answers with the working directory inside a
store, and answers identically to the same command run from any worktree
of the project:

```sh
cd "$(roady roadmap store)"
roady roadmap overview && head -1 gen/tasks.csv
```

`roady` here is the name on the `PATH`, where the
[README](../../README.md#installation) puts it: a store has no `bin/`,
so the launcher path the other examples use does not resolve once the
working directory is the store.

`overview` writes `<store>/gen/tasks.csv` wherever it is run from, so a
path relative to the store only resolves standing in it; from a
checkout, `gen/tasks.csv` names a directory that is not there. That is
one reason the duplicate search is [`search`](#roadmap-search) rather
than a grep over the file.

Nothing points anywhere for this to work. A store is recognised by its
own `.cairn/roady.yml` declaring no `store:`, and a repository found
above it wins, so a store nested in its checkout still resolves to the
checkout.

## Structure

```text
bin/roady_lib/roadmap/
├── model.py       Task, Milestone, Roadmap, status vocabulary
├── loading.py     directory -> model, and the errors it raises
├── schema.py      schema.yml -> the shape a task is written in
├── ranking.py     the ranking and the dependency filter
├── reporting.py   text and JSON rendering, for `next`
├── ordering.py    sort keys and the plan order, for `status`
├── holders.py     which branch holds which task, for `status`
├── aging.py       whether a ready task's plan predates what it waits on
├── listing.py     one line per task, for `status`
├── overview.py    CSV rendering, for `overview`
├── search.py      which tasks' files hold a term, for `search`
└── cli.py         add_group(), the handlers, and this group's exit code
```

Every handler starts by loading the roadmap through the same `_load`, so
a command cannot invent its own idea of what a task is. The group loads
for itself rather than being handed a `Roadmap` by the entry point,
because a group that reads no roadmap must not pay for one.

`Task` names the fields the commands reason about and keeps the whole
`00-meta.yml` mapping in `task.meta` beside them. That is what lets the
CSV carry a field nobody has taught the model about, while ranking still
works against typed attributes.

Consistency reporting lives in `loading.py`, so every command warns about
the same things: a status outside the vocabulary, a directory that does
not match its id, a duplicate id, and a missing `10-description.md`. No
command refuses to run over an inconsistent roadmap — an answer plus a
warning beats no answer. `status` adds two warnings of its own,
that the holder column could not be read and that a plan's age could
not be, through the same channel — so `--quiet` covers them too, and a
derived column never costs an answer.

`Roadmap.tasks` is keyed by id, so a duplicate has one winner there — the
first read. The others sit in `Roadmap.duplicates` **beside** the dict
rather than in it: re-keying it would reach dependency resolution, the
milestone lists, the CSV and the ranking, while making the defect visible
only needs the board, which is `listing.py`'s job.

`schema.py` reads what `schema.yml` declares — the metadata field order
and each field's type, the description's headings, the id prefixes — for
`roady task new`, which writes a task in that shape rather than carrying
a copy of it. Every accessor raises `RoadmapError` naming the key it
wanted: half a metadata file is worse than none, because the half that is
there looks complete.

`RoadmapError` derives from `RoadyError`, so the entry point reports it
as `error: …` with exit code 1 without knowing this group exists.

A further roadmap command is a new `add_parser` call in `cli.py` plus a
handler; the loading and model layers already carry what they need.

## Tests

```sh
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
```

The ranking tests build tasks in memory; the CLI and overview tests write
a small roadmap to a temporary directory and drive `main()` against it,
through the top-level parser, as `roady roadmap <command>`.
