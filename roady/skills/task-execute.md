---
name: task-execute
description: >
  Turn a prepared task into a reviewable change: check the plan's
  assumptions, follow its plan inside its boundaries, give evidence for
  each acceptance criterion, write the log and the result. Use when
  asked to execute, implement, work or do a task by its id.
---

# Execute Task Skill

Version: **3.1**

Turn a prepared task into a reviewable change.

```text
ready → in-progress → review
```

---

## Input

```yaml
task:    <task-id>          # required; 'F048' — an id, never a path
where:   roady task path <task-id>
expects: status is 'ready' or 'in-progress' — or 'review' sent back
         with findings, or 'blocked' resolved; `roady task start`
         takes all four
```

---

## What to read

```sh
cairn context <path>...
```

**First, for every path the plan names.** One command for the slice the
file is in and what that slice may reach, the decisions and principles
that bind it, the traps aimed at it, and the other unfinished tasks
already in it — four reads and a hope, in one answer. The query does not
have to exist, which is the case that matters: the file you are about to
add is a valid question. It names what to open next rather than inlining
it, so the pages below and the ones it prints are the reading.

`roady task path <ID>` prints the task's directory. A `ready` task
sits in the working set, at the top of `tasks/`; do not assume the tier,
and never write the path into a file.

* `00-meta.yml`
* `10-description.md` — why, and the acceptance criteria
* `30-plan.md` — how, its boundaries, and the preparer's assumptions
* the code and documentation those name
* `doc/toolbox.md` — which command answers which question, for anything
  this skill does not name

Do **not** read `schema.yml` or `instructions.md` to execute a task. They
describe how the roadmap is maintained, not how a task is run. Everything
execution needs is in this file.

---

## The contract

```yaml
before:
  status: ready
  depends_on: every target is done
during:
  status: in-progress     # roady task start <ID> — never by hand
  log: append to 40-log.md
after:
  status: review          # roady task review <ID> — never by hand
  result: 50-result.md exists
never:
  - commit the worked repository on the user's behalf, or push. The
    store is the exception, and only through roady, which commits it as
    itself and only ever this task's own directory
  - run `roady task accept` — that is the maintainer's judgement
  - modify another task, unless this task's plan names the file and the
    field it may add — a declarative field on a finished task is not a
    rewrite of its history, and nothing else qualifies
  - edit a milestone's meta.yml   # that belongs to task-create / task-update
  - widen the scope the plan drew
```

### Under a lead

When a lead session launched you, its brief may take over steps of this
skill: the status changes, `roady task review`, which files to read, and
the commit — the commit only when the session was given permission to
commit. Follow the brief where it says so, name each step it took over
in `50-result.md`, and escalate to the lead what you would otherwise
escalate to the maintainer.

---

## 1. Start

```sh
git switch -c <type>/<TaskID>-<slug> main    # <type> from the commit vocabulary in CLAUDE.md
```

The branch is cut from `main`, never from the worktree's own branch and
never from `origin/main`. **`main` has to be the one this worktree can
reach** — accepting fast-forwards or refuses, so a branch cut from a
stale `main` is one the maintainer cannot land. Then start the task and
open `40-log.md`:

```sh
roady task start <TaskID>
```

It sets `in-progress` and commits that task's directory alone in the
store, so the board says the task is being worked and the worked
repository's pre-commit hook has nothing to report about it. A task
sent back from `review`, or a `blocked` one whose blocker is gone,
starts the same way. A `backlog` task is refused — by its status, or by
a directory still in `backlog/` whatever its status says — because its
plan has not been read: that is `roady task ready`, and the
maintainer's. A directory in `archive/` is refused as finished.

The working set is scanned by that same check, so nothing written during
execution — the log, the result — may spell a real task path. Write
`<store>/tasks/<id>-<slug>/`, or name the task by its id.

**In a worktree, Claude Code refuses a Bash call it cannot verify.** Read
files with Read; change them with Edit or Write, not `cat`, `sed`, a heredoc
or a script. Edit and Write refuse an existing file Read has not opened.
Spell each path out, never in a variable or `$(…)`; run git in its own call.

**Check the plan's assumptions against your own tree before the first
edit.** They are under `Definition of done` in `30-plan.md`. The
preparer wrote them without seeing your tree, and work may have landed
since. Check each one and write in `40-log.md` whether it held and what
showed it. A broken assumption is a log line, not an escalation: adjust
your understanding and go on. Stop and escalate only when a broken
assumption leaves no way to follow the plan inside its Boundaries; that
is a preparation defect, as below. A plan written under the old contract
lists gate lines with expected output there: read them as the
preparer's assumptions, not as the proof.

Generated output the checkout ignores is not part of the change:
regenerating it to make the branch compile crosses no boundary and
enters no diff. A Boundary naming a code generator is about whether this
task alters a generated shape, never about whether the tree builds.

If the plan turns out to be wrong, correct the plan and say in the log what
changed and why. A plan that no longer describes the work is worse than no
plan.

**A plan that is ambivalent is not a plan that is wrong.** A fact that
turned out false is yours to correct and log, and so is a broken
assumption. Two parts of the plan that cannot both be honoured — the
Strategy against the Boundaries, a step that makes a later one
unreachable — are a preparation defect, and resolving one on your own is
how the task's shape stops being the one the maintainer agreed to. Stop
and escalate; take the answer from the maintainer and log it as theirs.
The same holds when the plan contradicts the task's own Goal or
Acceptance Criteria, or a rule the repository documents for the paths the
plan names and the plan does not mention.

---

## 2. Implement

Follow the plan's checklist. Stay inside its Boundaries — they were settled
with the user during preparation and are not yours to renegotiate. If the
work cannot be done inside them, stop and say so rather than stepping over
them quietly.

Files to Modify is the plan's forecast, not a boundary. A file the change
needs that the list missed — a caller, a stub, a doc the change makes
false — is edited and named in the log; only the Boundaries forbid a
file.

---

## 3. Show it is done

**After the change, give evidence for each acceptance criterion** in
`50-result.md`: any command, test or reading, with what it showed. One
piece may serve several criteria, or several serve one. **Each piece
must be able to fail:** run it on the base too, or say what it would
show without the change. A check that answers the same on both says
nothing about your change. A reviewer who did not write the change
judges the evidence. Five shapes of check do not answer their question:

* a grep that finds the comment explaining the absence it looks for
* a grep for a phrase that line wrapping split in two
* a check that was already true on the base tree
* a diff against `main`'s tip, which moves, instead of the base
* a new file that `git status` or `git diff` does not show

**Run the product checks the diff touched**, starting from the ones
`30-plan.md` lists and adding what the diff turned out to need. They
are the project's own commands; `doc/toolbox.md` lists them and says
what each covers. A check run by hand against a running stack is run
only when the plan names it. A product check that fails is run on the
base too: a failure the base has as well predates your branch, and the
result says so.

**Start the long checks in the background and write `50-result.md` while
they run**: in sequence, the slower of the two is wasted. Send each check's
whole output to a file at a literal path and read its result there; to see
more of it, read more of that file, never run the check a second time.

Report failures with their output. Never summarise a failure away.

---

## 4. Write it down, in the right place

Three destinations, and the choice matters more than the wording:

```yaml
architecture_doc:
  what: "a fact about how the system or a framework behaves"
  test: "would someone who does not know this write wrong code?"
  where: "beside its subject — the theming doc for a theming trap: a
          heading stating the claim, a `trap:` block carrying the code
          paths it is about, then the prose. There is no global file to
          fall back on; doc/architecture/traps/schema.yml is the format
          and `cairn context` is what reads it."

adr:
  what: "a decision whose reach outlives this task"
  rule: "record it in doc/adr/ — frontmatter on the schema, the argument
         in prose. A decision left in a task description is invisible the
         moment the task is archived, which is where drift starts."
  read: "doc/adr/00-RULES.md before writing one, doc/adr/schema.yml for
         the fields. It applies to a decision settled *with the user*
         during execution, not to every judgement call the plan already
         covers."

40-log.md:
  what: "what happened during this execution"
  keep: [dead ends, corrections from the user, why the plan changed, blockers]
  drop: [narration of steps that worked, timestamps, restating the plan]
```

The log is append-only and is read by whoever picks this area up next. It
is not a diary — an entry earns its place by recording something a reader
could not reconstruct from the diff.

---

## 5. Result

`50-result.md` describes the **final state**, not how it got there. If
review sends the task back, update the file in place; never append an
amendment history. Answer each finding in `40-log.md`, under a heading
`Review round N`: what you changed, or why you did not. Sections:

```yaml
Commit:        the proposed message, in the repo's commit format. Do not commit.
Summary:       what changed and why, for a reviewer deciding where to look
Acceptance Criteria: per criterion, the evidence and what it showed
Changes:       the files and what each one now does
Tests:         the product checks that ran, what passed, what was checked
               by hand or on a device
Documentation: what was updated, and what was deliberately left alone
Follow-up:     work this uncovered and did not do
```

---

## 6. Finish

**Put the task up for review yourself, as the last thing you do:**

```sh
roady task review <ID>
```

One command, and never a hand-edited status: it sets `review`, moves the
directory into the tier that status implies, and commits the log, the
result and the metadata together — limited to this task's own directory,
because the store is one repository shared by every worktree.

**Do not wait for the maintainer to commit the code first.** The two are
independent — that commit is in the worked repository and this one is in
the store — and the board is how the maintainer finds out there is
anything to review at all. A task left in `in-progress` after the work
is done is a task nobody knows to look at.

Then propose the commit message for the worked repository, and stop. The
maintainer commits it; accepting later refuses a tree that still has
uncommitted changes in it, which is where that gets caught.

A reviewer who did not write the change then judges it, by the
`task-review` skill, and the maintainer accepts:

```sh
roady task accept <ID>
```

That merges the branch into `main`, records `done` and the archive in
the store, puts the worktree back on the branch it lives on and deletes
the merged branch. **Do not run it yourself.** A task you have just put
up for review has not been reviewed.

If the task cannot be finished, leave it `in-progress` — `roady task
start` set it — or set `blocked` in `00-meta.yml`, say why in the log,
and stop — without `roady task
review`, which would claim work that is not there. Do not hide a blocker
behind partial work.

---

## Principles

* Correctness over speed, but use the tools instead of being one.
* Existing architecture over new patterns.
* An explicit decision over a silent assumption.
