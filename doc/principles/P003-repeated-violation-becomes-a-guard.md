---
id: P003
kind: principle
title: An instruction violated twice becomes a guard
area: process
status: accepted
decided: 2026-08-17
rationale:
  - id: r1
    kind: empirical
    claim: >-
      CLAUDE.md was sharpened twice about running fvm from the repository
      root instead of frontend/, and agents kept falling in. Two failed
      sharpenings are evidence that clarity was never the missing thing.
  - id: r2
    kind: logical
    claim: >-
      An instruction competes for attention with everything else in the
      context window and is re-read on every turn. A guard lives in the
      harness, costs no context, and cannot be crowded out.
alternatives:
  - name: Sharpen the instruction a third time
    rejected_because: >-
      The first two produced no measurable change. Repeating an
      intervention that did not work is how a rule book grows without
      getting more effective.
  - name: Accept it and correct the agent when it happens
    rejected_because: >-
      It moves a mechanical check onto the maintainer, every time.
# Reverse edges are derived, never written:
#   bin/cairn adr graph P003
binds:
  - bin/cairn_lib/guard/**
  - bin/cairn_lib/friction/**
  - doc/friction/**
  - skills/workflow-retro.md
  - .githooks/**
  - CLAUDE.md
---

# P003 — An instruction violated twice becomes a guard

Prose tells an agent what to do. A guard makes the wrong thing fail. The
second is not stricter than the first — it is *cheaper*, because it needs
no attention to work.

The trigger is deliberately mechanical: **twice**. Once is noise. Twice is
a pattern, and further sharpening has already been tried.

## What a guard looks like

```yaml
harness:   "a PreToolUse hook that refuses the call and says what to do instead"
tool:      "a command that makes the correct path the easy one"
structure: "a schema or a directory shape in which the mistake cannot be expressed"
```

The order matters: structure beats tool beats hook beats prose. A mistake
that cannot be expressed does not need catching.

## The feedback loop this needs

A guard can only be built if the violation was noticed, and the agent that
tripped is the one with the evidence — but it is also the one with the
wrong context and an interest in moving on. So the two halves are split:
whoever hit the friction **records** it in the project's friction inbox,
and [`workflow-retro`](../../skills/workflow-retro.md) **judges** it across
several tasks, with its own memory of what has already been dismissed.

The inbox is one directory per project, outside every checkout, and it is
where the recording half lands whatever activity was running — preparing a
task has no result file to write into. Its shape is
[`doc/friction/00-RULES.md`](../friction/00-RULES.md) and
`cairn friction list` is what a pass starts from.

That is what keeps this principle from turning every local annoyance into
a rule. Most friction is local. The point is to find the twice.

## Where it does not apply

Judgement cannot be guarded. A rule of the form "prefer X unless Y" has no
mechanical form, and forcing one produces a guard that fires on the cases
it should have allowed. If a rule cannot be violated *unambiguously*, it
stays prose.

Related: [P001](P001-tool-narrows-agent-argues.md) — a guard is that
principle applied to instructions rather than to queries.
