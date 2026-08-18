---
id: ADR-0002
kind: decision
title: One file per note
area: system
status: accepted
built: full
decided: 2026-01-03
rationale:
  - id: r1
    kind: logical
    claim: >-
      A snapshot is written whole, so the unit it is written into is
      the unit it is read from. One file per note makes a write atomic
      and a read one open.
alternatives:
  - name: One database for every note
    rejected_because: >-
      It adds a dependency for a property the filesystem already has,
      given ADR-0001.
refines:
  - ADR-0001
depends_on:
  - ADR-0001#r1
# Reverse edges are derived, never written:
#   bin/cairn adr graph ADR-0002
binds:
  - lib/store/**
---

# ADR-0002: One file per note

Each note is one file on disk, named by its id.

## Why

It follows from [ADR-0001](0001-a-note-is-one-snapshot.md): a snapshot
is written whole, so the unit written is the unit read.

## Consequences

A note's history is the file's history.
