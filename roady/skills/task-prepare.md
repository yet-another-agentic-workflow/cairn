---
name: task-prepare
description: >
  Take a roadmap task from backlog to ready: close the open questions,
  sharpen the description, write the execution plan and its boundaries,
  re-score. Use when asked to prepare, plan out or ready a task by its
  id.
---

# Prepare Task Skill

Version: **2.2**

Take a task from `backlog` to `ready`: enough context that an execution
agent can start without rediscovering the intent, and tight enough that it
cannot drift.

```text
backlog → ready
```

---

## Input

```yaml
task:    <task-id>          # required; 'F048' — an id, never a path
where:   roady task path <task-id>
expects: status is 'backlog'
```

---

## Scope

```yaml
may:      [edit the task's own files, ask the user, read anything]
must_not: [modify source code, implement the task, decide architecture alone]
```

A probe written, run and deleted inside the session, never committed, is
reading the code, not modifying it.

### Under a lead

Under a lead, the maintainer is not in the session. Close each open
question with the best-grounded default, list it under `## Open to veto`
at the top of `30-plan.md`, and run `roady task ready` only if the brief
says so.

---

## What to read

* `instructions.md` in the store (`roady roadmap store`) — the workflow
  and the scoring rules
* the task's `00-meta.yml` and `10-description.md`
* its epic, its milestone, and every `depends_on` target
* the ADRs and architecture docs the work would touch
* `doc/toolbox.md` — which command answers which question, for anything
  this skill does not name

`roady task path <ID>` finds the directory. A task waiting to be
prepared sits in `backlog/`; do not assume a tier, and never write the
path into a file.

---

## 1. Close the open questions

Preparation is where a task earns its `ai_confidence`. Every question you
leave unasked caps the score at 3, however good the plan reads. Ask the
user; check each answer against `doc/adr/` and the architecture docs; where
an answer contradicts one, name the ADR in the task and say the change is
intended.

Do not leave a design branch for the executor to pick. That is how two
tasks end up implementing different halves of a decision.

---

## 2. Sharpen `10-description.md`

Keep the five sections: Abstract, Context, Goal, Acceptance Criteria,
Evidence. Preserve what is there; remove only what is wrong. Acceptance
criteria must be testable — a criterion nobody can check is a wish.

Prefer clarification over expansion, and keep it short. A wall of text
costs the executor context it needs for the code.

---

## 3. Write `30-plan.md`

The plan carries everything the executor acts on:

```yaml
Analysis:               what the code does today, with file references
Implementation Strategy: the approach, and the shapes rejected on the way
Files to Modify:        each file and the reason it changes
Task Checklist:         ordered steps
Boundaries:             what must not be touched, and why
Definition of done:     runnable commands, scoped to what this task can affect
Risks:                  what could go wrong and what would show it
```

**Boundaries** are the section that prevents scope drift. They come out of
this preparation session — "do not touch `_withLabels`, the editor's watch
must not start re-running on document writes" — and nothing else in the
repository records them. Be specific: name the file, the symbol, the
behaviour that must not change.

**Say what has to be proven, not how to prove it.** A checklist step, a
test-list entry or a risk is a claim — "no frame shows the default
order", "the tombstone survives a second collection". Writing the steps
that would demonstrate it is test design, and test design can only be
checked by writing the test, which preparation does not do. A recipe
that cannot isolate what it names passes every intermediate assertion
while being wrong, and the executor pays for it: name the claim, and
leave the mechanism to whoever runs it.

**Definition of done** is a gate, not a wish. Name only the checks this
task's scope can affect: a frontend card refactor does not need the backend
suite. Where a check is mechanical, write it as a command whose output
settles the question. Take it from the project's `doc/toolbox.md`, which
says what it covers; a gate naming a command that project does not ship
is one nobody can run. One project's, as an illustration of the shape:

```sh
cd frontend && fvm flutter analyze          # no issues
cd frontend && fvm flutter test             # all green
grep -rn "NoteService" lib/notes/trash/     # returns nothing
```

**Write each mechanical line narrow enough that only this task's change
can move it.** The executor establishes its baseline before the first
edit, so the line does not have to be true today — it has to be *about*
the change: the new type's name rather than the word `direction`, the
directory the code moved to rather than the one it sits in. A line the
whole tree answers is one whose verdict is the executor's reading, which
is the thing the check was there to replace.

---

## 4. Finish

Verify the metadata is consistent, dependencies are understood, and the
plan matches the goal. Re-score `ai_confidence` against the rubric in
`instructions.md`, with `ai_confidence_reason` whenever it is below 5.

**A plan the executor cannot follow without deciding something is not
ready.** Read the Boundaries and the Definition of done back against the
Implementation Strategy and the Checklist, and confirm each can be
honoured alongside the others: a step a boundary forbids, a recipe its
own gate rejects, a step that makes a later one unreachable. Do the same
against the task's Goal and Acceptance Criteria, and against the rules
already documented for the paths the plan names — `cairn context <path>`
is what lists them. What you cannot make agree comes to the maintainer
here, where it is cheap, and not to the executor, where it is not.

**Leave the files uncommitted, and do not set `ready` yourself.** What
preparation produces is a plan somebody is about to be held to, and the
maintainer reads it before it becomes the thing execution follows. So
the skill stops here and hands over the one command that finishes it:

```sh
roady task ready <ID>
```

It sets the status, moves the directory into the tier that status
implies, and commits both — limited to this task's own directory,
because the store is one repository shared by every worktree and
another agent may be preparing its own task in the same second. Running
it again after a round of edits is ordinary; it reports `nothing to
commit` when there is nothing new.

Say in chat what was decided and what is still open, and name that
command as the next step. If preparation is incomplete, say what is
missing instead — a task moved to `ready` with an open question is a
defect that surfaces during execution, when it is expensive.
