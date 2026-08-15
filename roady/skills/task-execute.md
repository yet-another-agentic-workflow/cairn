# Execute Task Skill

Version: **1.0**

## Purpose

Execute a prepared roadmap task.

This skill transforms a task from an execution-ready status into a completed implementation awaiting review.

Expected transition:

```text id="3z4r9x"
ready → in-progress → review
```

The skill is responsible for implementation work.

---

## Scope

This skill MAY:

* modify application source code
* modify tests
* modify project documentation
* update task execution artifacts
* update task metadata according to the workflow

This skill MUST NOT:

* change the task objective without updating the task definition
* ignore dependencies
* silently expand scope
* modify unrelated tasks

---

## Input

A roadmap task prepared for execution.

Read:

* `roadmap/schema.yml`
* `roadmap/instructions.md`
* task files defined by the schema
* relevant project files

The task MUST satisfy the requirements for execution defined by `schema.yml`.

---

## Objective

Implement the task according to:

* task description
* execution prompt
* implementation plan
* project architecture
* repository conventions

The goal is a complete, reviewable change.

---

## Process

## 1. Understand Context

Before modifying code:

* read task metadata
* read task description
* read execution prompt
* read execution plan
* inspect relevant code
* inspect related documentation
* verify dependencies

If the plan is incorrect or incomplete:

* update the plan
* document the change in the execution log

---

## 2. Start Execution

When beginning work:

* create a git branch to work in (<type>>/<TaskID>-<title>, where <type> is from convential commit)
* update task metadata according to the workflow
* start maintaining execution memory
* record relevant context and decisions

---

## 3. Implement

Execute the planned work.

During implementation:

* follow existing project patterns
* minimize unrelated changes
* keep architecture consistent
* update tests where appropriate
* update documentation where required

If new information changes the approach:

* update the plan
* record the reasoning

---

## 4. Validate

Before finishing:

Verify:

* implementation matches the task goal
* acceptance criteria are addressed
* tests pass or failures are documented
* documentation is updated where necessary
* no unintended scope was introduced

---

## 5. Document Result

Create the execution summary according to the requirements defined by `schema.yml`.

The result should allow a reviewer to understand:

* what changed
* why it changed
* how it was validated
* what remains open

---

## 6. Complete Execution

If the task is complete:

* update metadata according to `schema.yml`
* set `status: review` in `00-meta.yml`

If the task cannot be completed:

* update the task status appropriately
* document the reason

---

## Failure Handling

If blocked:

* do not hide the blocker
* document the cause
* update task status according to the workflow

If the implementation reveals that the task definition was wrong:

* stop expanding scope
* update the task definition
* move back into preparation if required

---

## Output

A task that:

* contains the completed implementation
* satisfies the execution requirements from `schema.yml`
* contains the required execution documentation
* is ready for human or automated review

The next workflow step is:

```text id="0sl3ga"
review-task
```

---

## Principles

Prefer:

* correctness over speed
* small focused changes over broad refactors
* existing architecture over new patterns
* explicit decisions over hidden assumptions

The purpose of this skill is to turn a prepared task into a reviewable change.
