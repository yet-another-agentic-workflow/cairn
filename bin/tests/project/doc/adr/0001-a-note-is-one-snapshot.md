---
id: ADR-0001
kind: decision
title: A note is one snapshot
area: system
status: accepted
built: full
decided: 2026-01-02
rationale:
  - id: r1
    kind: logical
    claim: >-
      A note is small and is edited by one person at a time, so sending
      the whole of it costs less than describing what changed and
      leaves nothing to reconcile.
  - id: r2
    kind: empirical
    claim: >-
      The fixture's notes are a few kilobytes each; an operation log
      for one of them is larger than the note.
alternatives:
  - name: An operation log per note
    rejected_because: >-
      It buys concurrent editing, which this project does not have,
      and costs a reconciler nobody can test.
# Reverse edges are derived, never written:
#   bin/cairn adr graph ADR-0001
binds:
  - lib/notes/**
---

# ADR-0001: A note is one snapshot

A note travels as its whole content, never as a description of what
changed in it.

## Why

Sending the whole note costs less than describing the change, and it
leaves nothing to reconcile. See `r1`.

## Consequences

Every writer replaces the note it holds. Nothing merges.
