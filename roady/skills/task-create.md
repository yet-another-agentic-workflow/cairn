---
name: task-create
description: >
  Turn an idea, a finding, a bug report or the tail of a design session
  into a structured roadmap task in the backlog, scored and placed. Use
  when asked to create, capture, file or add a task — there is no id
  yet; roady mints it.
---

# Create Task Skill

Version: **2.4**

Turn an idea, a finding, a bug report or the tail of a design session into
a structured task.

```text
new work → backlog
```

Creating captures work. It does not plan it and does not solve it.

---

## Input

```yaml
subject: <free text>        # the idea, finding, report or session outcome
id:      minted by 'roady task new'; never chosen, never guessed
```

---

## Scope

```yaml
may:      [create tasks, classify, score, link to existing work]
must_not: [implement, write a plan, set status to ready, modify source code]
```

---

## What to read

* `instructions.md` in the store (`roady roadmap store`) — the scoring rules
* existing epics and milestones
* related tasks, and the ADRs the work would touch
* `doc/toolbox.md` — which command answers which question, for anything
  this skill does not name

---

## 1. Do not duplicate

Search before writing: an existing task, an existing implementation, an
existing ADR. If the work is already represented, extend that task instead
of creating a second one.

The board answers the first of those, one line per task that holds the
word anywhere in its files — description, plan, log, result — in every
tier, done and cancelled included:

```sh
roady roadmap search trash
roady roadmap search "empty the trash"
```

A title is not the whole task, and an idea already captured is often
captured under a different word, so search for two or three before
concluding there is nothing. The term is a fixed string with case
ignored, and any run of whitespace in it or in the files is one space,
so a phrase is found where a file wraps it across a line break. Put
`--` before a term starting with `-`: `roady roadmap search -- -f`.
The status column tells a live duplicate, which you extend,
from a finished one, which you cite. The store searched is the first
line on stderr: an empty answer from the wrong board reads exactly like
"no duplicate".

---

## 2. Capture what the session knows

The common case is that a task is created at the end of a conversation
that already worked the problem out. That context is expensive to rebuild,
so write it down while it is still loaded:

```yaml
context:         what was understood, and what it rests on
open_questions:  what still has to be settled before this can be executed
affected_tasks:  other non-final tasks this would change or depend on
decisions:       what was already settled here, and the reasoning
```

Open questions are not a weakness in a task — they are the reason the task
can be picked up later without redoing the thinking. Write them down
explicitly rather than smoothing them over.

Distinguish clearly between known facts, assumptions and open questions.
Do not invent requirements to make a task look complete.

---

## 3. Classify, then let the tool write the skeleton

Choose the kind: `F` feature, `T` todo, `B` bug, `D` documentation, `U`
unclear. Prefer the smallest accurate classification; when the intent is
unclear, `U` is the honest answer.

The **id is not yours to choose** — three worktrees share one `.git`, and
an id picked by listing the directory you are standing in collides with
one picked next door:

```sh
roady task new --type F --slug <slug> --title "<title>"
```

It allocates against every branch and every working tree, and writes the
directory in `backlog/` with both files in the shape `schema.yml`
declares. `--dry-run` prints the id and the paths without writing, if you
want to see the id first. The slug is lower case words joined by hyphens,
and it should stay stable afterwards. Open both files with Read before you
fill them: Edit refuses a file Read has not opened.

What comes back is a skeleton: `id`, `title`, `status` and `created` are
filled and **every other field is empty, on purpose**. Filling them is
this step's work — epic, components, dependencies, the abstract, and the
scores below; the milestone comes last, through `task place`. An empty
field is a question; leaving one empty is not an option, and neither is
answering it to make the task look complete.

Fill `10-description.md`'s five sections — Abstract, Context, Goal,
Acceptance Criteria, Evidence — under the headings the command wrote.

The milestone is the one field you do not write by hand: placing the
task is the last step, § 6, after every other field is filled.

---

## 4. Dependencies are constraints, not associations

Add a dependency only when the work genuinely cannot proceed without the
other task. Not because two tasks share an epic, a component or a
milestone, and not because one appears earlier in a list.

Three kinds are real: a technical dependency (this needs that code to
exist), a knowledge dependency (this needs that decision), and a sequential
one (this must land after that, or the migration breaks).

A false dependency is expensive: it silently removes a task from
`roady roadmap next` for as long as it stands.

---

## 5. Score honestly

```yaml
impact:              1-10  how much is gained if this is done well
confidence:          1-10  how sure we are that doing it delivers that impact
ease:                1-10  how little work it is
ICE:                 impact × confidence × ease
evidence_confidence: 1-10  how sure we are the problem is real
consistency:         1-10  how far this area has drifted from the docs
ai_confidence:       1-5   how settled the task definition is
```

A task drafted from an idea nobody has examined is an `ai_confidence` of 1
or 2. Say so, and give `ai_confidence_reason`. Inflating it to make a new
task look ready defeats the only purpose the field has.

---

## 6. Place it, last

Assigning a milestone is one command, because it is one decision in two
files — and the position outranks every score, so it is not the half to
leave to a default:

```sh
roady task place <ID> --milestone v2 --after F026
```

`--before <ID>`, `--first` and `--last` say it the other ways. A
milestone with no position is refused.

**Last, because it commits.** `place` commits the milestone's order and
the task's `00-meta.yml` in one commit of the store, so every field
filled before it rides that commit, and a field filled after it is left
uncommitted with nothing but `roady task ready <ID>` to take it. Read
the `carried` and `left` lines it prints. The end of this skill is one
`left` line, the description waiting for the maintainer's read:

```text
  left tasks/backlog/<id>-<slug>/10-description.md: roady task ready <ID> commits it
```

Any other `left` line under the task is a field `place` did not commit:
one filled after it, or a milestone written by hand, which leaves it no
field to change and so no reason to commit `00-meta.yml`.

---

## Output

```text
roady task new --type <F|T|B|D|U> --slug <slug> --title "<title>"

<store>/tasks/backlog/<task-id>-<slug>/
  00-meta.yml         status: backlog; four fields filled, the rest yours
  10-description.md   the title and the five headings, all empty
```

The command writes the directory straight into `backlog/`, because that is
the tier its status implies. `roady task check` reports it if it ends
up anywhere else.

**It commits the task to the store**, limited to that task's own
directory — the board is one repository shared by every worktree, so a
commit of everything staged would carry whatever another agent was
preparing at the same moment. A task left uncommitted is one no other
worktree can see.

What the session leaves in the store:

```yaml
committed:   the skeleton, by roady task new
             the fields and the milestone's order, by roady task place
uncommitted: 10-description.md — the review gate; roady task ready <ID>
             commits it with the plan, once the maintainer has read both
```

A task left in no milestone has no `place` to commit its fields; they
ride `roady task ready <ID>` with the description. Both commands print
which files they carried and which they left, and the line under
`task new` says which command commits each file you fill.

Next step: `task-prepare`.
