---
name: design-sparring
description: >
  Think a design question through with the maintainer, from a picture of
  what is there now to the records and tasks that outlive the session.
  Use when asked to spar on, think through, explore or design something
  before any task exists.
---

# Design Sparring Skill

Version: **1.1**

Think a design question through with the maintainer, from a picture of
what is there now to the records that outlive the session. Sparring is
argument, not implementation: it leaves a decision and the work it
implies, never a commit.

```text
an idea → a diagram → options → records
```

---

## Input

```yaml
question: <free text>       # the design question, and the paths it touches
output:   records and tasks; never a commit, never a saved diagram
```

---

## Scope

```yaml
may:      [draw, argue, propose records, create tasks, ask the user]
must_not: [implement, modify source code, write a record the user has not
           settled, save a diagram as a file, decide a preference claim]
```

---

## What to read

* `cairn context <path>` — for every path the question touches, before
  drawing anything. The path does not have to exist, which is the case
  that matters here.
* the slice registries `.cairn/cairn.yml` declares — the substrate step 1
  draws from; `cairn arch usage` says how heavily each port is really
  used, which is what a structural cost is measured in.
* `doc/principles/README.md`, `doc/adr/README.md` — the frames, and what is
  settled. Re-deciding a settled question without naming it is what this
  reading prevents.
* `doc/toolbox.md` — for anything this skill does not name.

---

## Product and architecture

Almost every real question is both halves, so no lens is declared for the
session and the maintainer is not asked to classify a question before it
has been discussed. The separation is per claim, and only where it changes
who settles it:

```yaml
product:      what the app does for its user. The maintainer settles it,
              and how Google Keep actually behaves is the reference
architecture: what the code then has to be. Argue it, and bring the cost
```

**Name the crossing out loud**, in the clause that makes it: one half used
to answer the other — an architecture cost offered as a reason to change
what the product does, or a product requirement offered as the
justification for a structure. Both are legitimate moves and both are
invisible unless named. *"Holding the label filter across a restart costs
a table and a migration, so the cheaper product answer is to forget it"*
is a crossing, and the maintainer has to see it as one before agreeing.

A claim nobody has to settle is not marked at all: marking every sentence
is the failure mode, and the crossing is the case the rule exists for.

---

## 1. Draw the current state

Open with the affected scope as it is today, drawn in the terminal, before
any option. A question discussed without a picture of what is there gets
answered against what each side remembers.

Tag the drawing with its type, and name the language where it is not UML —
`C4 L2`, `flow`. UML is the default because it separates structure from
behaviour.

| Tag | Answers | Lines mean |
| --- | --- | --- |
| `CD` | what the structure is | association plain, composition a filled diamond, generalisation a hollow triangle, dependency a dashed open arrow; cardinalities where they carry a claim |
| `OD` | what one concrete case looks like | links between named instances `name:Type`; no cardinalities, and never a rule |
| `SD` | what happens over time between the parts | a solid arrow is a message, a dashed one a return; one interaction per diagram |
| `SC` | how one component behaves | states and transitions, `event [guard] / action` |

Three rules hold that table up:

* **The question picks the kind, not habit.** *Who depends on whom* is a
  `CD`, *what happens while the device is offline* an `SD`; the same boxes
  claim different things in each.
* **One arrow shape keeps one meaning for the length of the session.**
  Reusing a shape silently retypes every diagram already drawn.
* **A line the table does not fix follows UML and says what it means in a
  clause beside the diagram.** Precision where it matters is what survives
  without a toolchain; a notation specification is not read mid-session.

At slice level the picture is read off the registry — `owns`,
`may_depend_on`, the `via` each edge goes through — so the same question
draws the same diagram every time with nothing generating it. Below slice
level there is no substrate: read the code, and say so.

---

## 2. Options as diagram variants

Two to four, each a variant of the same diagram so the difference is
visible rather than described, and each carrying its cost in terms the
substrate can measure: which boundary moves, which port gains the traffic
(`cairn arch usage`), which record it contradicts (`cairn adr for
<path>`). End in a recommendation — options without one are a survey, and
a survey hands the decision back unargued.

A cost offered as the reason to change what the product does is a
crossing. Name it in the option that makes it.

---

## 3. Decide, or escalate

Read what the answer would touch before settling anything:

```sh
cairn adr for <path>     # which decisions and principles bind this scope
cairn adr graph <id>     # what rests on the record you would change
```

What may be settled here follows from the `rationale[].kind` of those
records, and the ladder is in `doc/adr/00-RULES.md`: a preference claim is
the maintainer's, and a product claim is one whether or not a record has
typed it as such yet. Escalate rather than argue past one.

A decision that contradicts a record is not settled until it is argued
against that record — changing one in isolation is what that page refuses,
and its edges are the paths the change travels along.

---

## 4. Close in one pass

At the end of the session, while the frame is still loaded, produce
everything it earned — not one artefact and a promise:

| Home | What goes there | Its shape is in |
| --- | --- | --- |
| `doc/principles/` | the frame other decisions fall out of | `doc/adr/00-RULES.md` |
| `doc/adr/` | a question settled at a stated cost | `doc/adr/00-RULES.md` |
| the roadmap | the work it implies | `task-create`; the id comes from `roady task new` and is never chosen |
| `doc/design-notes/` | the frame, where the session produced one | `doc/design-notes/00-RULES.md` |

Where the session produced only work, the tasks are the whole output and
no note is written — that test is on the design-notes rules page, and it
is what keeps the directory free of transcripts.

The note's `Outcome` block is what ties the rest together: the record
produced, the task ids, and `still_open` — one line per question the
session raised and did not close. An empty `still_open` has to say whether
everything was settled or the asking stopped.

Nothing is written before the maintainer has settled it — an empty
`alternatives:` under prose that argues against something is the tell that
this was skipped.

---

## Output

```yaml
in_the_terminal:   the diagrams, and the argument that used them
in_the_repository: what step 4 routed — the record, the tasks it created
                   in backlog/, and the note where there was a frame
never:
  - a diagram saved as a file. It is a wire format and the substrate
    redraws it; a stored picture is the artefact that goes stale
  - mermaid, unless a shareable artefact was asked for
  - source code. Sparring decides the work, task-execute does it
```

Next step: `task-prepare`, for whichever task the session created is
worked first.
