---
id: P001
kind: principle
title: Say it once
area: process
status: accepted
decided: 2026-01-01
rationale:
  - id: r1
    kind: logical
    claim: >-
      A fact written in two places is a fact that will disagree with
      itself. Whichever copy a reader finds first becomes the one they
      act on, and neither copy says which that is.
alternatives:
  - name: Repeat it where each reader looks
    rejected_because: >-
      It is cheaper to write and more expensive to keep true, and the
      cost lands on whoever reads the stale copy.
# Reverse edges are derived, never written:
#   bin/cairn adr graph P001
binds:
  - doc/**
---

# P001 — Say it once

Write a fact in the place that owns it, and point at it from everywhere
else.

## Why

Two copies of a fact disagree the first time one of them is edited, and
nothing marks which one is stale.
