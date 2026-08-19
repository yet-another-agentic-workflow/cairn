---
name: workflow-retro
description: >
  Judge the friction reports that have accumulated across several tasks
  and turn what recurs into a guard, a tool or a correction. Use when
  asked to run a retro, or to judge the friction inbox.
---

# Workflow Retro Skill

Version: **1.1**

Judge the friction that has accumulated across several tasks, and turn
what recurs into a guard, a tool or a correction. The agent that hit the
friction had the evidence and the wrong context; this pass has the
opposite, plus a memory of what was already dismissed.

```text
collect → count origins → decide by the ladder → propose
        → apply what is approved → write the memory
```

---

## Input

```yaml
scope: none                 # the whole inbox; 'cairn friction list'
                            # prints what no pass has judged yet
```

---

## Scope

```yaml
may:      [read the inbox, count, propose, edit prose the maintainer
           approved, create tasks, write the ledger and a pass note]
must_not: [write or edit a report, change code, run a repository's
           build, judge an item seen once, decide without approval]
```

The boundary that keeps a pass from becoming an implementation session:
**approved prose edits are made here; anything needing code becomes a
task.** A hook, a command, a schema, a test — those are `task-create`'s
business, and the note names the id rather than a diff.

---

## What to read

* `cairn friction list` — the pass starts here. It prints what the
  ledger has not judged, verbatim and oldest first, and clusters
  nothing. `--paths` says how many are waiting.
* `<store>/ledger.yml` — what was decided before, and why. Find the
  store with `cairn friction store`.
* `doc/friction/00-RULES.md` — the shape of a report and of the ledger.
  Do not restate it here or in a report; it is one page on purpose.
* `doc/principles/P003-repeated-violation-becomes-a-guard.md` — the
  ladder, and the case it excludes.
* Whatever an item is about: the skill, the rules page or the
  instruction it names. An item is judged against the current wording,
  not the wording it was written against.

---

## 1. Collect

Read every pending report end to end before deciding anything. Reading
one and acting on it is the local judgement this pass exists to replace.

An item that names a skill and a command at once is normal — the
reporter could not know which tool owns the fix, and deciding that is
this step's output, not its input.

---

## 2. Count origins, and say the count out loud

Name each item, and the origins it appears in:

```yaml
- item:    "a done-gate line that cannot fail, cannot run, or
            contradicts its own checklist"
  seen_in: [F058, F059, F061, F062, F068, F071, D011, D012]
- item:    "a check cannot see a file until git can"
  seen_in: [F059, F068]
```

Two reports say the same thing when the *situation* recurs, not when the
words match. That recognition is the whole reason a person or an agent
does this and a command does not.

Count by **distinct origin**, never by report: an origin worked twice
appends to one file, and one file may say a thing twice.

---

## 3. Decide by the ladder

**Twice is the trigger.** An item in one origin is named as local, said
so in the session, and left. Most friction is local; the point is to
find the twice.

For an item in two or more origins, take the highest rung that fits:

| Rung | What it means | Where it lands |
| --- | --- | --- |
| structure | a shape in which the mistake cannot be expressed | a schema, a directory layout, a required field |
| tool | a command that makes the correct path the easy one | a task against cairn or roady |
| guard | a check that fails the wrong call | a hook, a pre-commit check |
| prose | a sharpened instruction | a skill, a rules page, `CLAUDE.md` |

Structure beats tool beats guard beats prose. A mistake that cannot be
expressed does not need catching.

**Judgement cannot be guarded.** A rule of the form "prefer X unless Y"
has no mechanical form, and forcing one produces something that fires on
the cases it should have allowed. It stays prose however often it
recurs — and if it recurs anyway, the honest verdict is `dismissed` with
`revisit_if` naming what would change that.

An item the ledger already dismissed and that has appeared in a new
origin comes back. That is what the memory is for, in both directions:
a dismissal is not re-argued from scratch, and it is not permanent
either.

---

## 4. Propose, and wait

Bring the maintainer, per item: the count, the rung, and the one change
proposed — plus what it costs. Nothing is applied before that.

An item worth a task is proposed as a task, not started. An item worth
a sentence is proposed as the sentence, so the maintainer approves the
wording rather than the intention.

---

## 5. Apply what was approved

```yaml
prose:      edited here, in the session, in the file that owns the rule
code:       a task through task-create; the id goes in the note
structure:  a task, unless the change is one line of a schema the
            maintainer approved on sight
```

One rule changes in one place. An item that would need the same sentence
in two files is itself the finding — say so, and propose the single home
instead.

---

## 6. Write the memory

Two writes, both by hand, into the store:

* **`ledger.yml`** — every report just read joins `judged`, and every
  item gets an entry with its verdict. A dismissal carries `reason` and
  `revisit_if`; anything else is a dismissal that will be re-litigated
  next pass.
* **`<store>/passes/<date>-<slug>.md`** — only when the pass changed
  something. It names what changed and the task ids created. A pass that
  dismissed everything already wrote its answer in the ledger, and a
  note repeating it is a second copy that drifts.

Reports are never edited, moved or deleted, judged or not. A verdict is
per item and one item spans several reports.

---

## Output

```yaml
in_the_terminal:   the items, their counts, the rung each got, and what
                   was left as local
in_the_store:      the ledger, and a pass note where something changed
in_a_repository:   the prose edits the maintainer approved
in_the_roadmap:    one task per item needing code, in backlog/
never:
  - a report written, edited or deleted by this pass
  - a change applied before it was approved
  - a rule stated in a second place because it was easier than
    finding the first
```

Next step: `task-prepare`, for whichever task the pass created is worked
first.
