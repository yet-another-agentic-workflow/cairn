# The toolbox — roady

Which command answers which question about the **work**: what is
planned, what is being worked on, what is done. Every command roady
ships has a row here: what it is for, who reaches for it, and one or
two invocations you would actually type.

> **This page says what exists and why you would reach for it.
> `doc/reference/*.md` says how it works.**

So no row enumerates a flag. Parameters appear only inside an example
you could paste, and a reader who needs to know what a flag does follows
that row's reference. The four reference pages are
[`doc/reference/roadmap.md`](reference/roadmap.md),
[`doc/reference/task.md`](reference/task.md),
[`doc/reference/rfc.md`](reference/rfc.md) and
[`doc/reference/skills.md`](reference/skills.md);
[`../README.md`](../README.md) covers the tool itself — what to install,
the command tree, the exit codes.

The project's own records — decisions, slices, traps, and what governs a
path — are [cairn](../doc/toolbox.md)'s, and a project may adopt either
tool alone.

**A command without a row here is not shipped.**
`bin/tests/test_toolbox.py` holds both halves of that: every command in
the real parser tree has a row, and every `bin/roady` invocation on this
page names a command that exists. It checks that a row is there. It runs
nothing.

The rows marked **agent** are as much the point of this page as the rest
([P001](../../doc/principles/P001-tool-narrows-agent-argues.md)): a command is
deterministic, fast and costs no tokens, and working the same answer out
by reasoning is none of the three.

roady needs uv, which runs it on Python 3.11 or later with PyYAML, plus
git for the commands that ask what the repository holds — and for the
three that ask *when* it last held something: `roadmap next`, `roadmap
status` and `task path` read commit dates to say a plan has aged.
Without git they answer as they always did, minus that.

| Question |
| -------- |
| [What should I work on, and where does everything stand?](#what-should-i-work-on-and-where-does-everything-stand) |
| [Where is that task, and how do I make or move one?](#where-is-that-task-and-how-do-i-make-or-move-one) |
| [Is the board still honest?](#is-the-board-still-honest) |
| [This task is reviewed: finish it](#this-task-is-reviewed-finish-it) |
| [What does the maintainer owe an answer to?](#what-does-the-maintainer-owe-an-answer-to) |
| [Where is the board, and which procedure do I follow?](#where-is-the-board-and-which-procedure-do-i-follow) |

---

## What should I work on, and where does everything stand?

### `bin/roady roadmap next`

**Who** both · **Reference**
[`doc/roadmap.md`](reference/roadmap.md#roadmap-next)

Ranks the whole board — milestone order, then lifecycle status, then the
milestone's own sequence, then ICE — drops every task with a dependency
that is not `done`, and names the skill that moves the winner on. An
agent asked to pick something up otherwise opens every `00-meta.yml` and
ranks them itself, which is slower and disagrees with the board. It also
says whether the winner's plan predates work it depends on: `ready` and
unexecutable is a state nothing else reports.

```sh
bin/roady roadmap next
bin/roady roadmap next --json
```

### `bin/roady roadmap status`

**Who** both · **Reference**
[`doc/roadmap.md`](reference/roadmap.md#roadmap-status)

The whole board, one line per task — milestone, id, status, holder,
title — so filtering is `grep` and counting is `awk`, and the answer
costs one command rather than a walk over a hundred `00-meta.yml` files.
The holder column is derived from branch names across every worktree, so
"is somebody already on this?" is answered from `main`, before the work
is merged and without a claim anyone has to remember to release — which
is not a question this checkout can answer on its own at all. A `⚠` on
an id is a line to look at: a plan the work around it has overtaken, or
an id two directories claim.

```sh
bin/roady roadmap status | grep '^v1 '     # the milestone being worked
bin/roady roadmap status -d | grep '⚠'     # a prerequisite planned too late
```

### `bin/roady roadmap overview`

**Who** maintainer · **Reference**
[`doc/roadmap.md`](reference/roadmap.md#roadmap-overview)

Writes every task's metadata and its whole description to `gen/tasks.csv`
for the passes a spreadsheet is better at: re-scoring a milestone, or
reading fifty abstracts in a row. It is the one command in this group
that writes, and it writes only under `gen/`.
`bin/roady roadmap task-overview` is the same command under the name it
had as a script.

```sh
bin/roady roadmap overview
bin/roady roadmap overview --output gen/v1.csv
```

---

---

## Where is that task, and how do I make or move one?

### `bin/roady roadmap search <term>`

**Who** both, and **agent** especially · **Reference**
[`doc/roadmap.md`](reference/roadmap.md#roadmap-search)

Is this already on the board? One line per task whose files hold the
term — id, status, title — read from every file of every task in all
three tiers, so a duplicate captured under another title, or finished
long ago, is still found. The term is a fixed string with case lowered
and any run of whitespace taken as one space, so a phrase its file
wraps across a line break is found too; `--` goes before a term
starting with `-`. The store searched is the first line on stderr,
because an empty answer reads as "no duplicate" whichever board it came
from. It is the search `task-create` runs before writing anything.

```sh
bin/roady roadmap search trash
bin/roady roadmap search "pull cursor"
bin/roady roadmap search -- --roadmap
```

### `bin/roady task new`

**Who** both, and **agent** especially · **Reference**
[`doc/task.md`](reference/task.md#task-new)

Allocates the next free id against every working tree, every local branch
and every remote-tracking ref, then writes the two files in the shape
`schema.yml` declares, with every field that needs judgement left empty.
Three worktrees share one `.git` here, so an id worked out by listing the
directory you are standing in collides with one worked out next door —
and the collision stays invisible until the branches meet. It is the half
of creating a task that has one right answer.

```sh
bin/roady task new --type B --slug trash-restores-twice \
    --title "Restore from trash runs twice"
bin/roady task new --type B --slug trash-restores-twice \
    --title "Restore from trash runs twice" --dry-run
```

### `bin/roady task touching <path>`

**Who** agent · **Reference**
[`doc/task.md`](reference/task.md#task-touching)

Who else is already in this code. It reads what every unfinished task
*says* — its description and its plan — rather than a field somebody
would have had to keep true, so it needs no backfill and is honest
today. Where it is wrong it over-returns, which costs a read rather
than hiding a collision.

This is the one question cairn asks roady:
`bin/cairn context <path>` prints the answer as its `tasks` section, by
running this command. Asked by hand it is the same answer without the
four other sections.

```sh
bin/roady task touching frontend/lib/notes
bin/roady task touching frontend/lib/notes backend/src --json
```

### `bin/roady task deriving <ID>`

**Who** agent · **Reference**
[`doc/task.md`](reference/task.md#task-deriving)

What came out of a decision or a principle. Only the forward half of
that edge is ever written down — the task carries
`derives_from: [P001]` and the record carries nothing — so the reverse
is a question about the work records. `bin/cairn adr graph <id>` prints
it beside the edges it computes itself, by running this command.

```sh
bin/roady task deriving P001
bin/roady task deriving ADR-0012 --json
```

### `bin/roady task path <ID>`

**Who** both, and **agent** especially · **Reference**
[`doc/task.md`](reference/task.md#task-path)

The task's directory, one line and nothing else, so it composes into the
next command. A task moves tier twice in its life — into the working set
when it is prepared, into the archive when it is accepted — while its id
never changes, so an agent that remembers a path is remembering something
with a short life, and one that guesses a tier guesses wrong. Referencing
a task by its path is also a finding: see `bin/roady task check` below.

On **stderr**, and only there, it warns when that task's plan predates
work it depends on. This is the command an executor runs to resolve an
id — it is where the warning is read — and stdout stays the one line
every skill composes with.

```sh
bin/roady task path D011
cat "$(bin/roady task path D011)"/10-description.md
```

### `bin/roady task place <ID>`

**Who** both · **Reference**
[`doc/task.md`](reference/task.md#task-place)

A task's milestone is one line in its `00-meta.yml`, and its position is
one line in that milestone's `tasks:` list. Editing either by hand leaves
the other behind and the two then disagree silently. The position is the
half that outranks every score — it is where the plan overrides ICE — so
a milestone given without one is refused rather than appended.

```sh
bin/roady task place F014 --milestone v2 --after F026
bin/roady task place F014 --first        # reorder where it already is
```

### `bin/roady task organize`

**Who** both · **Reference**
[`doc/task.md`](reference/task.md#task-organize)

Puts every task in the tier its status implies, with `git mv`, so the
move is staged alongside the status edit that caused it and lands in one
commit. Both directions are the same command, because the tier is a
function of the status rather than of a direction of travel. An agent
that moves the directory itself gets the rename unstaged and the commit
refused.

```sh
bin/roady task organize          # every task that is out of place
bin/roady task organize F059     # only this one, in either direction
```

---

---

## Is the board still honest?

### `bin/roady task check`

**Who** both · **Reference**
[`doc/task.md`](reference/task.md#task-check)

Four rules in one pass: a file naming a task by its path, a task
outside the tier its status implies, an id two directories claim anywhere
in the repository, and a task and a milestone that contradict each other.
Every finding names the command that repairs it. The pre-commit hook runs
this same check, so running it yourself only moves a refusal earlier,
where it is cheap — which is the whole reason an agent should run it
before proposing a commit rather than after one is refused. Ids narrow
the answer to those tasks' findings; the store it read is the first
line on stderr.

```sh
bin/roady task check
bin/roady task check F048
```

### `bin/roady task check --install-hook`

**Who** maintainer, once per clone · **Reference**
[`doc/task.md`](reference/task.md#the-hook)

Points `core.hooksPath` at the tracked `.githooks/`, where `pre-commit`
runs the check above. Turning it on is per clone because that setting is
git config rather than repository content, so a fresh clone has the hook
script and not the hook. Worktrees sharing one `.git` are turned on
together, and running it twice is safe.

```sh
bin/roady task check --install-hook
```

---

---

## This task is prepared: hand it to the maintainer

### `bin/roady task ready <ID>`

**Who** agent (`task-prepare`) · **Reference**
[`doc/task.md`](reference/task.md#the-transition-commands)

Sets `ready` in `00-meta.yml`, moves the directory into the tier that
status implies, and commits both in the store, as roady. Preparing
writes the description and the plan and leaves them uncommitted, so the
maintainer reads them before anything is recorded; this is the step
that says they have been read.

The commit is limited to this task's directory. One store is worked by
every worktree at once, so a commit of everything staged would carry
whatever another agent was preparing at the same moment, under a
message about this task. Nothing to commit is reported and is not a
failure — re-running it after a round of edits is ordinary.

```sh
bin/roady task ready F060
```

---

---

## This task is being worked: say so

### `bin/roady task start <ID>`

**Who** agent (`task-execute`) · **Reference**
[`doc/task.md`](reference/task.md#the-transition-commands)

The same transition, to `in-progress`, and the first thing an execution
does after cutting its branch. Set by hand, the status was refused by
the harness or left the directory in the wrong tier, where the worked
repository's pre-commit hook refused every code commit over it. It
starts a task that is `ready`, `review` (sent back with findings),
`blocked` or already `in-progress`, and refuses a `backlog` one, naming
`task ready`: its plan has not been read. The directory is read as well
as the status, so a task still in `backlog/` is refused the same way
whatever its status says, and one in `archive/` as finished — `start`
never moves a directory out of either. A hand-set `in-progress` left in
`backlog/` is repaired by `task ready`, which moves it.

```sh
bin/roady task start F060
```

---

---

## This task is worked: put it up for review

### `bin/roady task review <ID>`

**Who** agent (`task-execute`) · **Reference**
[`doc/task.md`](reference/task.md#the-transition-commands)

The same transition, to `review`. It commits the log and the result the
execution wrote along with the status, so the branch and the board stop
disagreeing about whether the work is finished. The work itself is a
commit on the task's own branch and is nothing to do with this.

```sh
bin/roady task review F060
```

---

---

## This task is reviewed: finish it

### `bin/roady task accept <ID>`

**Who** maintainer · **Reference**
[`doc/task.md`](reference/task.md#task-accept)

The one transition that touches three things at once: `review → done`
in `00-meta.yml`, the directory into `tasks/archive/`, and both
committed in the store, as roady. The status edit is the one that gets
forgotten, and by the time it is noticed the branch has usually been
merged — which costs an interactive rebase plus a hard reset across the
other worktrees. The whole task directory rides that commit, so the log
and the result an execution wrote are archived with it rather than left
untracked. Which commits did the work is recorded too, taken from the
branch tip; `--sha <repo>@<sha>` names them instead, which is what a
change spanning two repositories needs.

**It lands the branch too.** The task's branch is merged into `main`
fast-forward only, the worktree is put back on the branch it lives on,
and the merged branch is deleted. Every move is a pointer moving
forward and every one is checked before anything is written, so a
branch it will not accept is left exactly as it found it — with the
reason, and the command that would fix it. Each git command is printed
as it runs, because these write repositories the maintainer is not
standing in. Nothing here pushes.

**Work `main` already holds is recorded, not landed.** Where the
branch reached `main` first, `HEAD` has nothing ahead of it and the
landing refuses; `--sha` naming this repository's commit by its hash,
which `main` has to contain, writes the store alone — nothing merged,
switched or deleted. A branch name, a tag or `HEAD~1` is refused: the
record keeps what was typed, and those move.

Accepting is the maintainer's step and deliberately has no skill, which
is why `bin/roady roadmap next` reports `human-review` for a task sitting
in `review`. The judgement before the accept, by a reviewer who did not
write the change, is `task-review`.

```sh
bin/roady task accept F060
bin/roady task accept F060 --sha keepclone@d6c4c3d --sha cairn@50b4c5c
bin/roady task accept F060 --dry-run
bin/roady task accept F060 --sha keepclone@d6c4c3d  # main holds it
```

---

---

## What does the maintainer owe an answer to?

A question a lead cannot settle alone is an RFC, a record in the store
beside the tasks. **An RFC is a question — its options, the reviewers'
verdicts and, once there is one, the answer — and it can stay open. An
ADR is a lasting rule for the product, kept in the project by cairn,
and one possible result of an RFC, which then names it in
`becomes_artifact`.**

### `bin/roady rfc waiting`

**Who** maintainer, and the lead reporting to them · **Reference**
[`doc/rfc.md`](reference/rfc.md#rfc-waiting)

The questions that wait for a human: every `proposed` RFC with a human
reviewer whose verdict is still `pending`, one line each with how many
tasks it blocks. Computed from the store rather than narrated, because
a lead counting it by hand reported every question answered with four
open.

```sh
bin/roady rfc waiting
```

### `bin/roady rfc show <ID>`

**Who** maintainer · **Reference**
[`doc/rfc.md`](reference/rfc.md#rfc-show)

One RFC, always in the same order: title, why, the state with the
counts of blocked tasks and related records, the reviewers, a short
"Needs attention" only when something does — an answer no human gave,
a rule the header breaks — then the options with the recommendation
marked. Plain text and aligned columns, read in a minute.

```sh
bin/roady rfc show RFC003
```

### `bin/roady rfc new`

**Who** agent (the lead) · **Reference**
[`doc/rfc.md`](reference/rfc.md#rfc-new)

Allocates the next free RFC id against every working tree and branch of
the store's repository, writes the header with every key the schema
declares — empty but the id, the title and `draft` — and the body's
headings, and commits that directory alone in the store, as roady. An
RFC nobody committed is one no other worktree sees.

```sh
bin/roady rfc new --slug keep-deleted-notes \
    --title "Keep deleted notes for thirty days"
bin/roady rfc new --slug keep-deleted-notes --title "..." --dry-run
```

### `bin/roady rfc path <ID>`

**Who** agent · **Reference**
[`doc/rfc.md`](reference/rfc.md#rfc-path)

The RFC's directory, one line, so it composes into the next command; an
RFC is referred to by its id, as a task is.

```sh
bin/roady rfc path RFC003
```

### `bin/roady rfc state <ID> <state>`

**Who** agent (the lead), maintainer · **Reference**
[`doc/rfc.md`](reference/rfc.md#rfc-state)

Moves an RFC along the flow the schema declares — the maintainer's RFC
process — rewrites the one `state:` line and commits the RFC's
directory alone. A move the flow does not list is refused, and so is
one after which the RFC would break a rule: `accepted` without an
answer, or without a required reviewer's accept. Naming the state the
RFC already has commits its edits.

```sh
bin/roady rfc state RFC003 proposed
bin/roady rfc state RFC003 draft       # commit the edits, stay a draft
```

### `bin/roady rfc check`

**Who** both · **Reference**
[`doc/rfc.md`](reference/rfc.md#rfc-check)

Reads every RFC header against the `rfc:` section of the store's
`schema.yml`. A value outside a closed set, a key missing or unknown,
an option or a task named that is not there, or `accepted` without an
answer and every required accept is an error, and exits 2; a word
outside the vocabulary and an unusual number of options are warnings.
It reads no prose and no history: it says what the headers say now.

```sh
bin/roady rfc check
```

### `bin/roady rfc perspective <name>`

**Who** agent (the reviewer) · **Reference**
[`doc/rfc.md`](reference/rfc.md#rfc-perspective)

The absolute path of the project's file for one perspective — what that
point of view cares about and the questions a review answers for it.
The files are in the project's repository, so this answers from a
checkout only; the review skill names this command rather than a path,
and the place can move without editing the skill.

```sh
bin/roady rfc perspective engineering
cat "$(bin/roady rfc perspective user)"
```

### `bin/roady rfc review <ID>`

**Who** agent (the reviewer, by the `rfc-review` skill) · **Reference**
[`doc/rfc.md`](reference/rfc.md#rfc-review)

Writes one agent's verdict, comment and date into the pending agent row
the lead added for that perspective, and commits the RFC's directory
alone. It never writes a human's row, never a row that already has a
verdict, and refuses an RFC that is not a draft or proposed: the
command is the guard, not a sentence in the skill.

```sh
bin/roady rfc review RFC003 --perspective user --verdict questions \
    --comment "Answer 2: nothing tells a user a note is kept 30 days."
```

### `bin/roady rfc outcomes`

**Who** both, for the workflow retro · **Reference**
[`doc/rfc.md`](reference/rfc.md#rfc-outcomes)

How often an agent's review changed an outcome: one line per RFC an
agent reviewed, `changed` when an agent rejected it or the answer is
not the recommended option, then the two counts. Whether reviews stay
is decided by this number, not by an opinion. Writes nothing.

```sh
bin/roady rfc outcomes
```

### `bin/roady rfc verdict <ID>`

**Who** agent (the lead), after the maintainer's yes; maintainer ·
**Reference** [`doc/rfc.md`](reference/rfc.md#rfc-verdict)

Writes a verdict in a human's name into that human's reviewer row —
the verdict, the option an accept accepts, their words, the date and
who recorded it — and commits the RFC's directory alone under a
subject saying the verdict was recorded in a human's name and by whom.
Every verdict ever recorded stays: a re-answer keeps the earlier one.
The lead reads the exact row back to the maintainer and runs this only
after their yes. It refuses an agent's row, as `rfc review` refuses a
human's.

```sh
bin/roady rfc verdict RFC003 --perspective maintainer --verdict accept \
    --option A --comment "Six colours, as recommended." --recorded-by lead
```

### `bin/roady rfc signed`

**Who** maintainer · **Reference**
[`doc/rfc.md`](reference/rfc.md#rfc-signed)

Everything recorded in a human's name, across every RFC, newest first:
the date, the RFC, the perspective, the verdict with the option the
human's accept named, `earlier` on one a later verdict replaced, and
who recorded it. Every verdict ever recorded stays: a re-answer keeps
the earlier one. Nothing proves a person wrote a row, so this is where
the maintainer reads what stands in their name. Writes nothing.

```sh
bin/roady rfc signed
```

---

---

## Where is the board, and which procedure do I follow?

### `bin/roady roadmap store`

**Who** both, and **agent** especially · **Reference**
[`doc/roadmap.md`](reference/roadmap.md#roadmap-store)

Where the work records are. The store is a sibling of the checkout
rather than a folder in it, so an agent told to read the workflow cannot
find it by looking around — and the four skills that used to name the
path each carried a different stale version of it. Printing it does not
create it.

```sh
bin/roady roadmap store
cat "$(bin/roady roadmap store)/instructions.md"
cd "$(bin/roady roadmap store)" && bin/roady roadmap status
```

The store is a place commands run, not only a path they print: standing
in the task directory `task path` gave you, the board answers as it does
from any worktree, and every worktree — one inside the checkout too —
prints the same store. `task accept` and `task check --install-hook`
are the two that refuse there, because they need a working tree and a
store is not one; `task check` runs and skips its path scan.

### `bin/roady skills list`

**Who** both, and **agent** especially · **Reference**
[`doc/skills.md`](reference/skills.md#skills-list)

Which procedures this installation ships — one per task activity,
`rfc-review` for the agent reviewing an RFC, and `milestone-lead` for
the session driving a milestone through agents — and the one line each
carries about when to reach for it. A skill ships with roady rather than
with the store because it names commands, and one naming a command the
installed version does not have is the drift shipping them together
prevents. The name it prints is what every document refers to — never
a path — and, for every task skill but `task-review`, what `roadmap
next` reports as the action.

```sh
bin/roady skills list
bin/roady skills list --paths
```

### `bin/roady skills path <name>`

**Who** agent · **Reference**
[`doc/skills.md`](reference/skills.md#skills-path)

The file one skill is written in. The skills are inside the
installation, not inside the store or the project, so anywhere `roady`
is on the `PATH` can read one without knowing where it was installed.

```sh
bin/roady skills path task-prepare
cat "$(bin/roady skills path task-execute)"
```

### `bin/roady skills install <directory>`

**Who** maintainer · **Reference**
[`doc/skills.md`](reference/skills.md#skills-install)

Writes one `<name>/SKILL.md` link per skill into a directory the caller
names, for a harness that discovers procedures by reading one. A link,
not a copy: editing a skill here changes what every project that linked
it reads, with nothing to re-run, and only adding or removing a skill
needs this command again. Claude Code does not need it: it reads the
skills from the cairn checkout as a plugin — see
[Installation](../../README.md#installation).

```sh
bin/roady skills install ~/.local/share/agents/skills
```

---
