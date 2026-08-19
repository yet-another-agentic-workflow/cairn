---
name: task-split
description: >
  Break one roadmap task into smaller tasks that can each be prepared,
  executed and reviewed on their own. Use when asked to split, break up
  or divide a task by its id.
---

# Split Task Skill

Version: **2.1**

Break a task into smaller ones that can be prepared, executed and reviewed
on their own.

```text
one task → several focused tasks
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
may:      [create tasks, move context into them, update dependencies,
           deprecate or keep the original]
must_not: [implement, write execution plans, modify source code,
           split to raise the task count]
```

---

## What to read

* `instructions.md` in the store (`roady roadmap store`)
* the task's files, its epic, its milestone, its dependencies
* `doc/toolbox.md` — which command answers which question, for anything
  this skill does not name

---

## When to split

* it carries several unrelated goals
* its acceptance criteria describe different outcomes
* it needs sequential phases that could be reviewed separately
* two agents could work on the parts independently

## When not to

* the parts are tightly coupled and only make sense together
* a part on its own delivers nothing reviewable
* review would get harder rather than easier
* the task is already the right size

---

## 1. Find the real units

Look for the seams the work already has — a functional boundary, a
component boundary, a decision that has to land before the rest. Prefer
splits that produce independently understandable tasks over splits that
produce equally sized ones.

---

## 2. Create the new tasks

Each gets its own id, a title that stands alone on the board, the epic and
milestone it belongs to, and the context it needs — moved, not duplicated.
Carry the evidence with the part it belongs to.

The id is not yours to choose, and a split is where inventing one hurts
most: several tasks are created in one pass, and three worktrees share one
`.git`, so ids picked by reading the directory you are standing in collide
next door and stay invisible until the branches meet.

```sh
roady task new --type F --slug <slug> --title "<title>" --dry-run
roady task new --type F --slug <slug> --title "<title>"
```

`--dry-run` prints the id the next task will get without writing anything,
which is how you see the ids a split is about to consume. Run the command
once per part; each call allocates against everything that exists.

---

## 3. Wire the dependencies

Work out what genuinely has to land first, and record only that. Splitting
is the moment false dependencies get introduced, because the parts feel
sequential even when they are not.

Put each new task in its milestone and in the order it should run, which
is one command per task:

```sh
roady task place <ID> --milestone v2 --after F026
```

---

## 4. Handle the original

```yaml
keep:      "it still means something as an umbrella — the parts hang under it"
deprecate: "the new tasks fully replace it"
```

Either way, the relationship stays recorded in the metadata so that one
file leads to the other.

---

## 5. Validate

Ids are unique, references resolve, no cycles were introduced, and no
information was lost. The first of those is a command rather than a read
— it sweeps every branch and working tree, which this checkout cannot see
on its own:

```sh
roady task check
```

If the task cannot be meaningfully split, say why and leave it alone — an
artificial subtask costs more than a large task does.
