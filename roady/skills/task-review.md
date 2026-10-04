---
name: task-review
description: >
  Judge a task another agent executed: read its criteria, its evidence
  and its change with a fresh context, run your own checks, and end in
  one of three exits. Use when asked to review, check or judge a task by
  its id.
---

# Review Task Skill

Version: **1.0**

Judge whether a task in `review` is done. You did not write the change.

```text
review → accept | back to the executor | signal to the lead
```

## Input

```yaml
task:    <task-id>          # required; an id, never a path
where:   roady task path <task-id>
expects: status is 'review'
```

## Scope

```yaml
may:      [read anything, run any check, write probes in a scratch
           directory and delete them]
must_not: [edit the change, edit the task's files, run a roady command
           that writes, change a status, open an RFC, decide a product
           question]
```

You write no file. Your report goes to whoever started you: the lead,
or the maintainer where no lead runs.

## What to read

Start fresh. Do not take the executor's reasoning from the chat; read
the files.

* `10-description.md` — the acceptance criteria. They are the contract
* `30-plan.md` — the boundaries, and the preparer's assumptions
* `40-log.md` — what changed during the work, and why
* `50-result.md` — the evidence, under `Acceptance Criteria`
* the change, in the executor's worktree:

```sh
git merge-base main HEAD                    # the base; main's tip moves
git diff <base>                             # committed or not
git status --short --untracked-files=all    # new files git diff leaves out
```

## 1. Judge the evidence

For each acceptance criterion:

* **Does the evidence show it?** Evidence is a command, a test or a
  reading, with what it showed. One piece may serve several criteria.
* **Could it have failed?** Run it on the base, or say what it would
  show without the change. Evidence that answers the same on both says
  nothing about the change.

The old done gate produced five shapes of check that did not answer
their question. Look for them in the evidence:

* a grep that finds the comment explaining the absence it looks for
* a grep for a phrase that line wrapping split in two
* a check that was already true on the base tree
* a diff against `main`'s tip, which moves, instead of the base
* a new file that `git status` or `git diff` does not show

## 2. Run your own checks

Run them; do not reason about what they would show.

* **Break what each load-bearing test guards.** Change the code it
  protects, run the test, see it fail, restore the code.
* **Probe outside the plan**, against a real oracle where one exists:
  the real tool, the real environment.
* **Read the documentation** the change touched, and look for the pages
  it made false.
* **Check the rules on the changed paths** with `cairn context <path>`,
  where cairn is installed.

Delete every probe when you are done. Leave the tree as you found it.

## 3. Choose the exit

```yaml
accept:  every criterion is shown, and nothing you found breaks a
         criterion or a written rule
back:    to the executor, for more evidence or an explanation. Each
         finding carries the command and the output that showed it
signal:  to the lead, or the maintainer where no lead runs, when the
         question needs someone who answers for the product: users
         affected, hard to undo, wide scope, a written rule broken,
         the direction of the product. State it in two sentences
```

A signal does not stop the review: finish the other criteria and report
both. The lead decides what a signal becomes.

## 4. Report

One short block per criterion and per finding, then the exit.

```yaml
criteria:
  - criterion: <its text, shortened>
    shown:     yes | no | partly
    by:        <the evidence or your own check, and what it showed>
findings:
  - what:      <what is wrong>
    shown_by:  <the command, and the lines of output that matter>
exit:          accept | back | signal
signal:        <two sentences; only with the signal exit>
```

## 5. A second round

When the executor answers, read its answer to each finding and re-run
the command that showed it. A finding is closed when the command shows
it closed, not when the answer says so.
