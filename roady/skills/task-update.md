---
name: task-update
description: >
  Keep a task honest when the understanding of it changes — its scope,
  dependencies, milestone placement and score, and the same in the tasks
  around it. Use when asked to update, re-scope, re-score, re-place or
  block a task by its id.
---

# Update Task Skill

Version: **2.2**

Keep a task honest when the understanding of it changes — and keep the
tasks around it consistent with that change.

```text
existing task → updated task
             (+ related non-final tasks, + milestone order)
```

---

## Input

```yaml
task:    <task-id>          # required; 'F048' — an id, never a path
where:   roady task path <task-id>
expects: any status that is not final
```

---

## Scope

```yaml
may:      [edit task definition, metadata, dependencies, milestone placement,
           and the same in related non-final tasks]
must_not: [implement, modify source code, write an execution result,
           bypass the execution workflow]
```

---

## What to read

* `instructions.md` in the store (`roady roadmap store`) — the scoring rules
* the task's files, its epic, its milestone, its dependencies
* the tasks that reference it, and the ADRs it touches
* `doc/toolbox.md` — which command answers which question, for anything
  this skill does not name

---

## When to use it

Requirements changed, an assumption broke, a dependency moved, the priority
shifted, the scope needs clarifying, or a decision taken while executing
another task invalidated something here.

That last case is the one that matters most. A decision changed during
execution has to reach the tasks that were built on the old one — otherwise
the drift is only discovered when they run, and by then the errors have
accumulated.

---

## 1. Work out the reach

Determine what the change touches: description, metadata, classification,
milestone, and which other non-final tasks assume what is being changed.
Update those in the same pass.

Two searches find them, and neither is a judgement call. `--details` puts
the `depends_on` column on every line, so one grep answers "who is waiting
on this?" — the task's own line matches too:

```sh
roady roadmap status -d | grep F014
```

A task can assume another without depending on it, and that shows up as
prose rather than as a field:

```sh
grep -rl F014 "$(roady roadmap store)/tasks"
```

Both are cheap and neither is complete on its own. What you do with the
hits is the judgement: a task that merely mentions this one may need
nothing.

---

## 2. Preserve the reasoning

Do not silently replace what a task used to mean. Keep the previous context
where it still explains something, and say what changed. The directory's
slug stays as minted when the title changes; a task is reached by its id.
Project decisions
belong in `doc/adr/`, not in a task's history.

---

## 3. Re-score

Recompute `ICE` when `impact`, `confidence` or `ease` changed. Re-score
`ai_confidence` whenever the definition changed — an edit to the Goal or
the Acceptance Criteria caps it at 3 until the task is grounded again.

---

## 4. Decide the status

```yaml
no_change:       "clarification, or an approach change inside the same goal"
ready → backlog: "execution assumptions changed — it needs re-preparing"
in-progress → backlog: "the approach changed and is not yet understood"
```

Never move a task backwards without writing down why.

A status change that crosses a tier takes the directory with it, in the
same commit:

```sh
roady task organize <ID>     # the top level -> backlog/
```

`ready → backlog` and `in-progress → backlog` both cross. The other
updates here — a score, a milestone, a sharper description — do not.

A milestone is two files, so it is one command rather than an edit:

```sh
roady task place <ID> --milestone v2 --after F026
roady task place <ID> --first          # reorder where it already is
roady task place <ID> --milestone none # out of the plan
```

Moving a task between milestones takes its id out of the old order in
the same operation. A milestone with no position is refused: the order
outranks every score, and it is the half that gets skipped.

---

## Failure handling

If the update turns the task into a different piece of work, do not
overwrite it. Create a new task, split it, or deprecate the old one — the
record of what was abandoned is worth keeping.

When a change is large or the right answer is not obvious, spar with the
user before editing. An update made on a guess is harder to undo than one
that was never made.
