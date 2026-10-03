# Rules for friction

Where a friction report goes, what it may say, and what the ledger
remembers. Read this before writing a report or running a retro pass —
not before reading one.

```yaml
the_inbox:      <store>/reports/<skill>-<origin>.md
the_memory:     <store>/ledger.yml
the_pass_notes: <store>/passes/<date>-<slug>.md
where_the_store_is: cairn friction store
the_reader:     cairn friction list
the_judge:      skills/workflow-retro.md
the_principle:  doc/principles/P003-repeated-violation-becomes-a-guard.md
```

**Friction is recorded by whoever hit it and judged by somebody else.**
The agent that tripped has the evidence and the wrong context: it is
deep in one task, it cannot see whether this recurs, and it has an
interest in moving on. The judgement needs several tasks at once, no
stake in any of them, and a memory of what was already dismissed
([P003](../principles/P003-repeated-violation-becomes-a-guard.md)).

---

## The store is one per project, and outside every checkout

One inbox per project — not one per tool, and not one per skill. An
item routinely names a skill and a command at once, and the reporter
cannot know which tool owns the fix; deciding that *is* the judgement.

The store is a directory beside the checkouts rather than inside one,
because three to five worktrees share one project: a store in the tree
either silos per worktree or has to be tracked and merged. It is named
by `friction.store` in `.cairn/cairn.yml`, and `cairn friction store`
prints it.

It is not a git repository. Losing it with a machine costs the accrued
context and no capability — the tools, the skills and the rules are in
git, and a lost inbox refills from the next session onward.

## A report is written by the activity that hit the friction

```text
<store>/reports/task-execute-F071.md

---
skill:  task-execute            # the skill that was running, or `session`
origin: F071                    # a task id, or a date when there is none
date:   2026-08-18
---

* The plan's inventory of contradicting documents came from prose, so
  the two it missed were found by grep in the last step instead.
```

One file per `(skill, origin)` pair. A second session on the same pair
**appends** to the file it finds rather than starting a second one, so
an origin worked twice reads as one story.

`origin` is a task id where the activity had one and the date otherwise.
`skill` is the skill that was running; a session that ran none says
`session`.

**The frontmatter is optional; the name is not.** The name already
carries `skill` and `origin`, and the file carries its date, so
`cairn friction list` reads a field the frontmatter leaves out from
those — a report that is only the bullets is a whole report. What the
frontmatter does say wins over the name and the file.

## There is no report when there was no friction

An agent required to file something finds something, and an inbox of
manufactured items is worse than an empty one — it makes the recurring
item harder to see, which is the only thing the inbox is for.

A plan, brief or description that turns out wrong about the code is not
friction: it was written knowing less than the executor knows, and
correcting it in the log is the work. Report it only when the workflow
made the error hard to see or costly to fix.

**Every session that ran a skill says in chat which it was**: either
`friction: none`, or the path it wrote. That line is the prompt for the
next pass; if it stops being said, that is itself friction.

## A report observes. It never proposes

Record what happened — the rule that was ambiguous, the check that could
not fail, the file that was not where the instruction said. Not what to
do about it. A proposal made from inside one task is the judgement taken
without the context that makes it possible, and it is the half P003
deliberately removes from the reporter.

Reports are never moved, rewritten or deleted once written, judged or
not. A verdict is per item and one item spans many reports, so a file
that had been consumed would take the other items' evidence with it.

## The ledger is the memory, and it is written by the pass

```yaml
<store>/ledger.yml

version: "1.0"
judged:  [task-execute-F058, task-execute-F059]   # report ids
items:
  - slug:       gate-line-that-cannot-fail
    seen_in:    [F058, F059, F061, F062, F068, F071, D011, D012]
    verdict:    acted            # or: dismissed
    action:     "task-prepare § Definition of done: a gate line must
                 distinguish the two states"
    reason:     ""               # why, when dismissed
    revisit_if: ""               # what would reopen it
    pass:       2026-08-18-gate-lines
```

`judged` is where the last pass stopped: report ids, so a pass resumes
without being told. `items` is what was decided: one entry per item,
carrying its verdict and — when it was dismissed — the reason and what
would reopen it.

They are separate on purpose. A verdict is per item; a report holds
several items and one item spans several reports. Nothing here is
validated by a schema; this page is the shape.

## Twice is the trigger

An item seen in **one** origin is named as local and left. An item seen
in two or more is judged, and P003's ladder gives the order of the
answer: **structure, then tool, then guard, then prose.** A mistake that
cannot be expressed does not need catching.

Judgement cannot be guarded. A rule of the form "prefer X unless Y" has
no mechanical form, and it stays prose however often it recurs.

## A dismissal stays dismissed unless it recurs

That is what the ledger buys. Without it every local annoyance is
re-litigated on every pass and the rule book grows. A dismissed item
that appears in a new origin comes back — `revisit_if` says what would
count — and the command never hides it: it prints what the ledger has
not judged, and clusters nothing.

## A pass writes a note only when it changed something

`<store>/passes/<date>-<slug>.md`, naming what was changed and the ids
of the tasks it created. A pass that dismissed everything wrote its
answer into the ledger already, and a note repeating it is a second copy
that drifts.

## What the command may do

`cairn friction list` reads the store, subtracts `judged`, and prints
the rest verbatim, oldest first. It writes nothing, creates nothing and
clusters nothing: "the same friction phrased differently" is semantic,
and per [P001](../principles/P001-tool-narrows-agent-argues.md) that is
the agent's half. The reference is
[`doc/reference/friction.md`](../reference/friction.md).

The ledger and the reports are written by hand, by the pass and by the
reporting agent, like every other record here.
