# Create Task Skill

Version: **1.0**

## Purpose

Create a new roadmap task from a new idea, finding, requirement, bug report or other source of work.

This skill transforms unstructured input into a structured roadmap task.

Expected transition:

```text id="new work"
    ↓
backlog
```

The skill creates the task definition.

It MUST NOT prepare the task for execution.

---

## Scope

This skill MAY:

* create new roadmap tasks
* classify task type
* assign metadata
* create initial task documentation
* identify relationships to existing roadmap items

This skill MUST NOT:

* implement the task
* create an execution plan
* write implementation prompts
* modify application source code
* set a new task's status directly to ready

---

## Input

Any source of new work, for example:

* user request
* bug report
* feature idea
* inventory finding
* TODO/FIXME discovery
* architecture concern
* documentation gap

Read:

* `roadmap/schema.yml`
* `roadmap/instructions.md`
* existing epics
* existing milestones
* existing tasks when relevant

---

## Objective

Create a task that captures the intent and context of the work.

The resulting task should allow a future preparation step to determine:

* what needs to be done
* why it matters
* where it belongs
* whether it should be implemented

---

## Process

## 1. Understand the Input

Analyze:

* the problem or request
* expected outcome
* affected areas
* available evidence
* existing related work

Do not assume implementation details unless they are already known.

---

## 2. Determine Task Type

Assign a semantic task ID according to `schema.yml`.

Choose the most appropriate id type to represent the task category.
Prefer the smallest accurate classification.
If the intent is unclear: use unclear.

---

## 3. Check Existing Work

Before creating a task:

Search for:

* duplicate tasks
* related tasks
* existing implementations
* existing ADRs
* related epics

If an existing task already represents the work:

do not create a duplicate.

---

## 4. Create Task Structure

Create a new task according to the repository schema.

The task starts in the backlog status.

The task MUST satisfy the schema requirements for that status.

---

## 5. Create Initial Description

The description should capture:

* context
* problem
* goal
* known acceptance criteria
* evidence

Do not invent missing requirements.

Clearly distinguish:

* known facts
* assumptions
* open questions

---

## 6. Assign Metadata

Set:

* task id
* title
* status
* epic if known
* milestone if known
* components if known
* dependencies if known

Score the task as defined in `instructions.md`:

* `impact`, `confidence`, `ease`, and `ICE` as their product
* `evidence_confidence` — how sure you are the problem is real
* `consistency` — how far the area has drifted from the documented
  architecture
* `ai_confidence`, with `ai_confidence_reason` whenever it is below 5

A task created from an idea nobody has examined is a 1 or a 2. Say so.
Inflating the score to make a new task look ready defeats the only
purpose the field has.

If a milestone is assigned, also add the task to the milestones meta.yml and select a proper rank in the tasks order. Also check the milestones description.md if it needs to be updated.

Preserve uncertainty where appropriate.

Do not force incomplete information.

---

## 7. Validate Result

Before finishing:

Verify:

* task follows `schema.yml`
* id is unique
* no duplicate task exists
* references are valid

---

## Output

A new task in:

```text
roadmap/tasks/<task-id>-<slug>/
```

with `status: backlog` in its `00-meta.yml`.

The task is ready for:

```text
prepare-task
```

---

## Failure Handling

If the input does not contain enough information:

Create the task as an unclear task if appropriate.

Do not fabricate requirements.

Capture uncertainty explicitly.

---

## Principles

Prefer:

* creating a task over losing information
* explicit uncertainty over false precision
* linking existing work over duplication
* small focused tasks over broad initiatives

The purpose of this skill is to capture work, not to solve it.
