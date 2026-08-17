---
id: P001
kind: principle
title: Tool narrows, agent argues
area: process
status: accepted
decided: 2026-08-17
rationale:
  - id: r1
    kind: logical
    claim: >-
      A filter that returns too much is harmless — the agent reads five
      records instead of three. A similarity search that returns the wrong
      record looks plausible and is therefore dangerous. Determinism is
      not a performance property here, it is a correctness property.
  - id: r2
    kind: empirical
    claim: >-
      Where this repository declares structure, agents hold it to ~100%:
      111/111 descriptions carry all five sections, 63/63 results carry
      theirs, and ICE was correct in 111 of 111 tasks. Where nothing was
      declared — 20-prompt.md — 48 of 67 files had no sections at all.
    evidence: ../design-notes/2026-08-17-agent-workflow.md
  - id: r3
    kind: logical
    claim: >-
      Reasoning the model spends on a question a command could answer is
      paid for twice: in latency, and in the context it displaces.
alternatives:
  - name: Let the agent search and reason over the whole corpus each time
    rejected_because: >-
      An agent does not grep for something whose existence it does not
      suspect. The failure is silent and looks like a confident answer.
derives:
  - "T021 cairn task path|check"
  - "F066 cairn adr for|graph|check"
  - "F069 cairn context"
  - "F070 cairn arch check"
  - "F061 id allocation across branches"
binds:
  - bin/**
  - doc/roadmap/skills/**
---

# P001 — Tool narrows, agent argues

Split every task between what is deterministic and what is judgement, and
give each half to the thing that is good at it.

Filtering 32 decisions down to the five that bind a path is code: it is a
set operation over typed fields, it always returns the same answer, and it
costs no tokens. Deciding whether a sixth decision contradicts those five
is not code: it needs the meaning of the claims, and a solver would need a
vocabulary nobody has written.

So the tool's job is to make the candidate set small enough to read
entirely, and the agent's job is to read it and argue. Neither does the
other's work.

## What follows from it

**A command instead of a convention.** When a skill instructs an agent to
work something out that a command could answer, the instruction is a
latent defect: it will be followed inconsistently, and every execution
pays for it again.

**Narrow, do not rank.** A filter that over-returns is safe. Anything that
scores or ranks candidates is deciding, and deciding is the other half.

**No silent truncation.** If a query bounds its output, it says so. A tool
that quietly returns the top five reads as "these are all of them".

## Where it does not apply

Judgement that depends on meaning stays with the model: whether two claims
say the same thing, whether a new decision breaks an old one, whether a
finding is worth acting on. Automating those produces confident wrong
answers, which is worse than asking.

Related: [P004](P004-structure-not-storage.md) is the same argument aimed
at knowledge management — the reason a database does not help is that it
narrows nothing that is not already narrow.
