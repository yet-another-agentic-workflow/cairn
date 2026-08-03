# Update Task Skill

Version: **1.0**

## Purpose

Update an existing roadmap task when new information, changed requirements, new decisions or improved understanding require changes to the task definition and keep a consistent roadmap in context of this task.

This skill maintains task accuracy without executing the task or any other task.

Expected transition:

```text id="xq3m4h"
existing task state
        ↓
updated task state
optional: updated other tasks state and task order in milestones
```

The skill keeps roadmap information current.

---

## Scope

This skill MAY:

* update task metadata
* clarify task descriptions
* update priorities
* update dependencies
* update epic or milestone assignment
* update assumptions and requirements
* adjust task scope

This skill MUST NOT:

* implement the task
* modify application source code
* create execution results
* bypass the execution workflow

---

## Input

An existing roadmap task.

Read:

* `roadmap/schema.yml`
* `roadmap/instructions.md`
* target task files
* related epic
* related milestone
* dependencies
* relevant project documentation when required

---

## Objective

Ensure that the task accurately represents the current understanding of the work.

After updating, another person or agent should be able to understand:

* what the task means
* why it exists
* whether it is still relevant
* what changed since creation
* what its new position in the roadmap is and why (milestone assignment and position in the milestones tasks order)

---

# When to Use

Use this skill when:

* requirements changed
* new information was discovered
* assumptions became invalid
* dependencies changed
* priority changed
* scope needs clarification
* task ownership changed
* roadmap organization changed

---

# Process

## 1. Understand the Change

Analyze:

* current task definition
* requested change
* impact on scope
* impact on dependencies
* impact on related tasks and roadmap (i.e. milestone association and position in the milestones tasks order)

Determine whether the change affects:

* description
* metadata
* execution preparation
* task classification
* milestone
* other similar tasks whose status is non-final

---

## 2. Preserve History

Do not silently replace important information.

When changing the meaning of a task:

* preserve relevant previous context
* explain significant changes
* keep historical reasoning where useful

For execution history:

use `40-log.md`.

For project decisions:

use appropriate project documentation.

---

## 3. Update Task Content

Update the affected task information.

Possible updates:

* title
* abstract
* description
* evidence
* components
* dependencies
* impact
* confidence
* ease
* evidence_confidence
* consistency
* milestone
* epic

Follow `schema.yml`.

Recompute `ICE` when `impact`, `confidence` or `ease` changed.

Re-score `ai_confidence` whenever the definition changed. An edit to the
Goal or the Acceptance Criteria caps it at 3 until the task is grounded
again — see `instructions.md`.

---

## 4. Review Status Impact

Determine whether the update affects execution readiness.

Examples:

### No status change

Minor clarification:

```text id="4y9u7r"
backlog → backlog
ready → ready
```

### Requires re-preparation

Execution assumptions changed:

```text id="t6o5qz"
ready → backlog
```

### Requires re-planning

Implementation approach changed:

```text id="7u9qvb"
in-progress → backlog
```

Do not move tasks backward without documenting why.

---

## 5. Validate Result

Before finishing:

Verify:

* task still conforms to `schema.yml`
* references are valid
* dependencies are valid
* metadata is consistent

---

## Output

An updated task that accurately represents the current state of knowledge.

The task remains in the appropriate workflow status.

The roadmap tasks that are in a non-final status are consistent across the context of this task.

---

## Failure Handling

If the requested update changes the task so significantly that it becomes a different piece of work:

Do not overwrite the existing task.

Consider:

* creating a new task
* splitting the task
* deprecating the old task

---

## Principles

Prefer:

* sparring with the user in case of doubt or major changes
* preserving context over rewriting history
* explicit changes over silent modifications
* updating existing tasks over creating duplicates
* keeping execution status separate from task definition

The purpose of this skill is to keep roadmap knowledge accurate.
