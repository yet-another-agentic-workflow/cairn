# Prepare Task Skill

Version: **1.0**

## Purpose

Prepare an existing roadmap task for execution by an AI agent.

This skill transforms a task from an non-ready status into a task that satisfies the requirements for execution according to `schema.yml`.

Expected transition:

```text
backlog → ready
```

---

## Scope

This skill prepares the task only.

It MUST NOT:

* modify application source code
* implement the task
* make architectural changes
* complete the task

---

## Input

A roadmap task that requires preparation.

Read:

* `roadmap/schema.yml`
* `roadmap/instructions.md`
* task files defined by the schema

Inspect additional project context when required to understand the task.

---

## Objective

Create enough context so that another agent can execute the task without rediscovering the original intent, but also define scope as specific as possible to prevent revent token burn and drift. Also, tend to keep it concise and short over walls-of-text to not burn unnecessary tokens.

The prepared task should have:

* clear purpose
* understandable scope
* actionable execution instructions
* a feasible implementation approach

---

## Process

### 1. Understand the Task

Analyze:

* task metadata
* description
* epic context
* milestone context
* dependencies
* relevant project documentation

Identify missing information or ambiguities.

---

### 2. Improve Task Definition

Update the task documentation where necessary.

Preserve existing knowledge.

Do not remove information unless it is incorrect.

Prefer clarification over expansion.

---

### 3. Prepare Execution Context

Create or update the execution preparation artifacts required by `schema.yml`.

The result should allow an execution agent to start without repeating the analysis phase.

---

### 4. Validate Readiness

Before completing:

* verify the task satisfies the schema requirements for `ready`
* verify metadata consistency
* verify dependencies are understood
* verify the planned work matches the task goal

Re-score `ai_confidence` against the rubric in `instructions.md`, with
`ai_confidence_reason` whenever it is below 5. Preparation is where the
score is earned: an open question you left unasked caps it at 3, however
good the plan reads.

---

### 5. Complete Transition

If preparation was successful:

* update task metadata according to `schema.yml`
* set `status: ready` in `00-meta.yml`

If preparation is incomplete:

* do not transition the task
* document remaining issues

---

## Output

A task that conforms to the `ready` status defined in `schema.yml`.

The task is now ready for the execution workflow.
