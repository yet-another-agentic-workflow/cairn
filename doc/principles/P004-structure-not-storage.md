---
id: P004
kind: principle
title: Structure is the problem, not storage
area: process
status: accepted
decided: 2026-08-17
rationale:
  - id: r1
    kind: logical
    claim: >-
      Consistency checking needs decisions expressed as propositions over a
      shared vocabulary. Writing that vocabulary is harder than writing the
      decisions, which is where the discipline fails in general — not at
      retrieval.
  - id: r2
    kind: empirical
    claim: >-
      At 31 decisions and 3.4 MB of tasks, retrieval takes milliseconds.
      Nothing measured pointed at a storage limit; what was missing was
      typed edges, a binding to code, and the kind of claim each rests on.
  - id: r3
    kind: logical
    claim: >-
      A similarity search returning the wrong record is indistinguishable
      from it returning the right one. A filter over typed fields cannot
      make that error.
  - id: r4
    kind: preference
    claim: >-
      The maintainer must be able to read back what the system believes.
      Plain YAML is auditable; an embedding is not.
    owner: user
alternatives:
  - name: Graph database for the decision graph
    rejected_because: >-
      It stores the edges that do not exist yet. Once they are typed YAML,
      a move to a store is mechanical — and may never be needed.
  - name: Vector index over ADRs and tasks
    rejected_because: >-
      Solves retrieval at a scale that is not present, and introduces a
      failure mode that looks like success.
  - name: Logic solver over the decisions
    rejected_because: >-
      Requires the shared vocabulary in r1. Worth revisiting only if that
      vocabulary ever gets written for another reason.
# Reverse edges are derived, never written:
#   bin/cairn adr graph P004
binds:
  - doc/adr/**
  - doc/architecture/**
  - doc/principles/**
  - roady/doc/principles/**
---

# P004 — Structure is the problem, not storage

When knowledge is hard to use, the instinct is to reach for a better store:
a graph database, an index, embeddings. Check first whether the semantics
are written down at all. Usually they are not, and no store supplies them.

A decision recorded as prose cannot be checked against another decision
however it is stored. The same decision with `binds:`, typed edges and a
`rationale` whose claims say what *kind* of claim they are can be filtered
deterministically — and then read and argued over by a model.

## The order of operations

```yaml
1: "name the semantics — what kind of thing is this, what does it bind, what does it rest on"
2: "type them — a small schema, extended only with a reason"
3: "query them — the smallest tool that answers the real question"
4: "only then, if it is slow: change where they are stored"
```

Step 4 is mechanical once 1–3 are done, which is exactly why it can wait.
Doing it first freezes the semantics you have not worked out yet into a
schema you will fight.

## The scale test

Before adopting a store, state the number at which the current one fails
and check it. Thirty-one decisions is not that number. Five hundred might
be, and by then the data is already typed.

## What is reusable, and what is not

The **shape** travels: typed edges, `rationale[].kind`, binding records to
artefacts, the rule that a decision outliving its task gets recorded. The
**vocabulary** does not: areas, components, what counts as a slice are
local, and must stay small and curated.

Shipping the shape without a vocabulary gives an empty schema; shipping
both gives a vocabulary that fits nowhere. That pairing is why this is
rarely solved off the shelf.

Related: [P001](P001-tool-narrows-agent-argues.md).
