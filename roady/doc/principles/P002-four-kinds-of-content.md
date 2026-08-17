---
id: P002
kind: principle
title: Four kinds of content, four homes
area: process
status: accepted
decided: 2026-08-17
rationale:
  - id: r1
    kind: logical
    claim: >-
      Definition, workflow state, execution memory and handover have
      different authors, different readers and different lifetimes. A
      single store for all four forces one lifetime on all of them.
  - id: r2
    kind: empirical
    claim: >-
      Every recurring pain in the roadmap traced back to one of the four
      sitting in the wrong place: status in a file that needs a commit,
      boundaries in a document nobody read, system knowledge buried in a
      task log, a result carrying its own revision history.
    evidence: ../design-notes/2026-08-17-agent-workflow.md
alternatives:
  - name: One task directory holding everything about a task
    rejected_because: >-
      It is what produced the problem. Knowledge with a longer life than
      the task ends up with the task's life.
derives:
  - "F059 tiered task directory"
  - "F060 cairn task accept"
  - "D012 re-file things-that-bit-us beside their subjects"
binds:
  - doc/roadmap/**
---

# P002 — Four kinds of content, four homes

Before deciding where something goes, decide which of these it is.

```yaml
definition:
  what:     why the work exists, what it must achieve
  author:   human and agent together
  lifetime: until the goal changes
  home:     10-description.md

workflow_state:
  what:     status, who holds it, what blocks it
  author:   a tool
  lifetime: the task
  home:     00-meta.yml, written by cairn

execution_memory:
  what:     dead ends, corrections, why the plan changed
  author:   the executing agent
  lifetime: as long as the area is worked on
  home:     40-log.md

handover:
  what:     what changed and how it was checked
  author:   the executing agent
  reader:   the maintainer, once
  home:     50-result.md
```

## The test

Ask who writes it, who reads it, and when it stops being true. If the
answers differ from the file it is going into, it is in the wrong place.

Two consequences that were not obvious before applying it:

**Workflow state has no business being hand-edited.** It is the only one
of the four with a machine author, which is why forgetting to set `done`
was a recurring cost rather than an occasional slip.

**Knowledge that outlives the task must leave the task.** A framework trap
learned during execution has a longer life than the work that found it, so
it belongs in the documentation of its subject. A decision has a longer
life still, so it becomes an ADR. What stays in the log is only what is
about *this execution*.

## Where it does not apply

Something genuinely spanning two kinds is a signal that it was described
at the wrong altitude, not permission to duplicate it. Split it, or pick
the longer lifetime and reference it from the shorter.
