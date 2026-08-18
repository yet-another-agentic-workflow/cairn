# Rules for design notes

A design note records thinking that has not settled. It is the third level
beside the two that hold what *has* settled:

```yaml
doc/design-notes/   flow      unbounded, generative, dated   — this directory
doc/principles/     principle few, settled, binding
doc/adr/            decision  many, settled, binding, concrete
```

---

## When to write one

After a session that produced decisions, principles or tasks — a design
sparring session, an architecture discussion, a product debate, a review
that turned into a rethink.

Not after ordinary execution: a task's own log and result already carry
that. The test is whether the session produced a **frame** — a model of a
problem that will shape later decisions — or only work.

---

## What it is not

```yaml
nicht: "ein Transkript"
```

The conversation is not the artefact. What survives is:

* **the frame** — the model that made the decisions obvious
* **the decision** — what was settled
* **the rejected alternative** — and why it was rejected

A thought that fits none of the three did not decide anything. Leave it out.

---

## Shape

```yaml
datei:   doc/design-notes/YYYY-MM-DD-<topic>.md
kopf:    "Date and Area (`process` or `system`) — the same `area` vocabulary
          the decision records use, so one filter covers all three levels"
körper:  "free. Measurements, the frames, what was settled, what was rejected
          with the reason. Prose where it argues, structure everywhere else."
```

**It must end with an `Outcome` block.** This is the one hard rule — without
it the note is a transcript, and nobody will read it twice:

```yaml
Outcome:
  principles: [P003]
  decisions:  [ADR-0034]
  tasks:      [T021, T022]
  still_open: "what was left unsettled, in one line each"
```

`still_open` is the part that makes a note worth reopening. A note with an
empty `still_open` either settled everything or stopped asking — say which.

---

## Afterwards

A design note is **never edited to stay current**. It is dated, and it
describes what was thought on that date. When the thinking moves on, write
a new note and let the old one stand — the record of what was believed
then is the point.

Only two edits are legitimate: correcting a factual error, and adding to
`Outcome` when a task or record that the note produced is created later.

---

## Where the pieces go

```yaml
frame_das_gilt:        doc/principles/
entscheidung_die_gilt: doc/adr/
arbeit:                doc/roadmap/tasks/
alles_andere:          "hier, oder nirgends"
```

See [P002](../../roady/doc/principles/P002-four-kinds-of-content.md) for deciding which
of those a piece of knowledge is.
