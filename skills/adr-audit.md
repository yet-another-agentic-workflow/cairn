---
name: adr-audit
description: >
  Read the decisions a project has settled and judge whether each still
  holds, then write the verdicts into the audit ledger. Use when asked
  to audit, re-judge or review the ADRs — the half of the check that
  needs meaning rather than a well-formed graph.
---

# Decision Audit Skill

Version: **1.1**

Read the decisions a project has settled and say whether they still
agree with each other. `adr check` proves the graph is well-formed; this
is the half that needs meaning.

```text
cairn adr audit → read → judge → propose → apply what is approved
                → write the ledger
```

An occasional deep pass, not a hook. It costs a model's attention over
every record, and the ledger is what stops the next pass paying it
again.

---

## Input

```yaml
scope:  none                # the whole corpus; 'cairn adr audit' says
                            # what is unjudged and what a pass already did
```

---

## Scope

```yaml
may:      [read every record and the code it binds, judge, propose,
           apply an approved metadata edit, write the ledger]
must_not: [edit a record's prose, title, claim, alternative or status;
           write a new record; change code; judge without naming the
           claims; write a verdict the maintainer has not seen]
```

The boundary that keeps this from becoming an editing session:
**metadata is described, prose is decided.** A missing `binds` glob or a
missing edge describes a decision that was already made, and fixing it
is bookkeeping. Changing what a decision *says* is a new decision, and
that is the maintainer's — it becomes a record edit they make, or a
task.

---

## What to read

```sh
cairn adr audit          # what to judge, and what is already judged
cairn adr audit --json   # the same, with each record's path
```

* every record the pass is handed, **end to end** — the prose, not the
  frontmatter. The frontmatter is what `check` already reads; the
  disagreements are in the argument
* `doc/adr/00-RULES.md` — the record format, the four edges, and the
  ledger's shape
* the standing verdicts the command prints. A dismissal is a decision
  somebody already made about these records; re-raising it without new
  evidence is the noise the ledger exists to remove
* whatever a record is *about*, where a claim turns on it — the code it
  binds, the document it names

Do not read the whole corpus twice. One pass, then judge.

---

## 1. Read everything before judging anything

A contradiction is a relation, and a reader holding one record cannot
see one. Read the whole set the command handed over, then start.

This is also why there is no pair heuristic: `binds` and the edges were
added to most corpora after the records were written, so a filter over
them would narrow by the least trustworthy field there is — and the gaps
in it are part of what this pass is looking for.

---

## 2. Judge, and separate the three kinds

```yaml
contradiction:
  what: "both cannot hold. Acting on one breaks the other"
  needs: "the two claims, quoted, and what a reader would do wrong"

tension:
  what: "they pull against each other, and a person should look"
  needs: "why it is not simply a contradiction"

metadata:
  what: "the records agree; what is written about them is wrong or
         missing — a binds glob that does not cover the code the
         decision is actually about, an edge that is not written"
  needs: "the field, and the evidence for the value"
```

**Name the claims, never the records.** `ADR-0009#r2` against
`ADR-0023#r1` is a finding somebody can check; "ADR-0009 and ADR-0023
disagree" is an opinion. A record with no claim id for what you mean is
itself a finding.

Everything else is a **dismissal**, and it is written down too. That is
what stops the next pass re-deriving it.

---

## 3. Propose

Report every finding to the maintainer before anything is written or
changed. Say for each one what kind it is, which claims it is about, and
what a reader would get wrong today.

Nothing is applied without an answer. A metadata edit made silently is
the failure mode this whole group exists to prevent: a wrong `binds`
glob makes `adr for` under-return, which reads as "no decision governs
this file".

---

## 4. Apply what was approved

Metadata only, and only where the maintainer said yes. Then:

```sh
cairn adr check          # a glob matching no tracked file is refused here
```

A contradiction is never fixed here. It becomes a record edit the
maintainer makes, or a task — `roady/skills/task-create.md`.

---

## 5. Write the ledger

`<records>/audit-ledger.yml`, whose shape is in `doc/adr/00-RULES.md`.
The command prints where it is. Two lists, and both are appended to
rather than rewritten:

* **`passes`** — one entry: the date, `scope: all`, every record read
  with the hash `adr audit --json` reported for it, and what the pass
  cost. The cost is the point of recording it at all: "run it often" is
  a decision, and it needs a price on it.
* **`verdicts`** — one entry per finding *and per dismissal*, carrying
  the claims and the hash each named record had. That `at:` block is
  what expires the verdict when a record is edited.

Then confirm:

```sh
cairn adr audit          # the verdicts read back as current
```

A verdict that comes back stale immediately means a hash was copied
wrong.

---

## 6. Finish

Say what was found, what was applied, and what is waiting on the
maintainer. Propose the commit message; do not commit.

Then say in chat which friction this ran into — `friction: none`, or the
path it wrote (`cairn friction store`).
