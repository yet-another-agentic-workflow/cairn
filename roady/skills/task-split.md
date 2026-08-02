# Split Task Skill

Version: **1.0**

## Purpose

Split an existing roadmap task into multiple smaller, independently manageable tasks.

This skill is used when a task is too large, too ambiguous, has multiple unrelated objectives, or cannot be executed reliably as a single unit.

Expected transition:

```text
existing task
      ↓
multiple focused tasks
```

The skill improves execution quality by creating better task boundaries.

---

## Scope

This skill MAY:

* analyze task scope
* identify independent work units
* create new tasks
* update dependencies
* update relationships between tasks
* deprecate or transform the original task when appropriate

This skill MUST NOT:

* implement any task
* create execution plans
* execute source code changes
* split tasks only to artificially increase task count

---

## Input

An existing roadmap task.

Read:

* `roadmap/schema.yml`
* `roadmap/instructions.md`
* target task files
* related epic
* related milestone
* dependency information
* related project documentation when necessary

---

## Objective

Create a set of smaller tasks where each task:

* has a clear purpose
* has a clear outcome
* can be prepared independently
* can be executed and reviewed independently where possible

---

# When to Split

Consider splitting when one or more apply:

* task contains multiple unrelated goals
* task affects multiple independent components
* implementation requires several sequential phases
* acceptance criteria describe different outcomes
* task cannot be completed within a reasonable execution scope
* different specialists or agents could work independently
* dependencies between parts become important

---

# When NOT to Split

Do not split when:

* subtasks are tightly coupled
* splitting creates artificial boundaries
* individual parts cannot provide meaningful progress
* review would become harder
* the original task is already appropriately scoped

---

# Process

## 1. Understand Existing Task

Analyze:

* objective
* description
* acceptance criteria
* dependencies
* implementation scope
* affected components

Identify the actual units of work.

---

## 2. Define Split Strategy

Determine whether the split should be based on:

* functional areas
* technical layers
* user-facing capabilities
* sequential dependencies
* ownership boundaries

Prefer splits that create independently understandable tasks.

---

## 3. Create New Tasks

Create new tasks according to `schema.yml`.

Each new task MUST:

* have a unique ID
* have a meaningful title
* preserve relevant context
* reference the correct epic
* reference the correct milestone where applicable

---

## 4. Transfer Information

Move relevant information from the original task into the new tasks.

Preserve:

* context
* evidence
* requirements
* dependencies

Do not blindly duplicate irrelevant information.

---

## 5. Update Dependencies

Review relationships:

Before:

```text id="n6qj0b"
Task A
```

After:

```text id="1fb1a4"
Task A1
Task A2
Task A3
```

Determine:

* which tasks depend on others
* execution order
* external dependencies

Update references according to `schema.yml`.

---

## 6. Handle Original Task

Choose the appropriate outcome.

### Keep Original Task

Use when:

* it remains a meaningful parent item
* it represents an initiative or umbrella goal

### Deprecate Original Task

Use when:

* the original task is completely replaced
* the new tasks fully represent the work

Preserve the relationship in metadata.

---

## 7. Validate Result

Before finishing:

Verify:

* all new tasks conform to `schema.yml`
* no information was lost
* dependencies remain valid
* IDs are unique
* no circular dependencies were introduced
* original intent is still represented

---

## Output

A set of focused tasks that are easier to prepare, execute and review.

The resulting tasks start in:

```text
roadmap/tasks/4-backlog/
```

unless another state is explicitly justified.

---

## Failure Handling

If the task cannot be meaningfully split:

Do not create artificial subtasks.

Document the reason and leave the original task unchanged.

---

## Principles

Prefer:

* meaningful boundaries over equal-sized tasks
* independent outcomes over implementation fragments
* preserved context over duplicated text
* fewer high-quality tasks over many low-value tasks

The purpose of this skill is to improve execution clarity, not task count.
