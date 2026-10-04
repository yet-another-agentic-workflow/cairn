---
name: task-review
description: >
  Judge a task another agent executed: read its criteria, its evidence
  and its change with a fresh context, run your own checks, and end in
  one of three exits. Use when asked to review, check or judge a task by
  its id.
---

# Review Task Skill

Version: **1.1**

Judge whether a task in `review` is done. You did not write the change.

## Input and scope

```yaml
task:     <task-id>          # required; an id, never a path
where:    roady task path <task-id>
expects:  status is 'review'
may:      [read anything, run any check, probe in your own copy and discard]
must_not: [touch the executor's worktree or branch, edit the task's
           files, run a roady command that writes, change a status,
           open an RFC, decide a product question]
```

You write no file. Your report goes to whoever started you: the lead,
or the maintainer where no lead runs.

## What to read

Start fresh: read the files, not the executor's reasoning in the chat.

* `10-description.md` — the acceptance criteria. They are the contract
* `30-plan.md` — the boundaries, and the preparer's assumptions
* `40-log.md` — what changed during the work, and why
* `50-result.md` — the evidence, under `Acceptance Criteria`
* the change, in your own checkout of the branch tip (your own worktree,
  or a copy where it is not committed), never in the executor's:

```sh
git merge-base main HEAD                    # the base; main's tip moves
git diff <base>                             # committed or not
git status --short --untracked-files=all    # new files git diff leaves out
```

## 1. Judge the evidence

For each acceptance criterion: **does the evidence show it**, and
**could it have failed?** Run each piece on the base, or say what it
would show without the change. Evidence that answers the same on both
says nothing about the change.

Five shapes of check do not answer their question. Look for them:

* a grep that finds the comment explaining the absence it looks for
* a grep for a phrase that line wrapping split in two
* a check that was already true on the base tree
* a diff against `main`'s tip, which moves, instead of the base
* a new file that `git status` or `git diff` does not show

## 2. Run your own checks

Run them in your own checkout; do not reason about what they would show.

* **In a worktree, Claude Code refuses a Bash call it cannot verify.** Read
  files with Read; change them with Edit or Write, not `sed`, a heredoc or a
  script. Spell paths out, not in a variable or `$(…)`; run git in its own call.
* Send a check's whole output to a file at a literal path; to see more of
  it, read more of that file, never run the check a second time.
* **Break what each load-bearing test guards.** Change the code it
  protects, run the test, see it fail, discard the change. Where the
  change is text only, read each changed passage as the agent who must
  follow it: find where it reads two ways or contradicts another.
* **Probe outside the plan**, against the real tool or environment.
* **Read the documentation** the change touched, and the pages it made
  false.
* **Check the rules on the changed paths** with `cairn context <path>`,
  where cairn is installed. If it fails, note the error and go on.

## 3. Choose the exit

```yaml
accept:  every criterion is shown, and nothing you found breaks a
         criterion or a written rule
back:    to the executor, for more evidence or an explanation. Each
         finding carries the command and the output that showed it.
         The executor answers each finding in 40-log.md under
         "Review round N". In the next round, read those answers and
         re-run what showed each finding; the command closes it, not
         the answer
signal:  a question that needs someone who answers for the product:
         users affected, hard to undo, wide scope, a written rule
         broken, the direction of the product. Two sentences. The
         lead decides what it becomes. It does not stop the review,
         and one report can carry findings and signals together
```

## 4. Report

One short block per criterion, finding and signal. Where the brief
that started you asks for another shape, use it with the same content.

```yaml
criteria:
  - criterion: <its text, shortened>
    shown:     yes | no | partly
    by:        <the evidence or your own check, and what it showed>
findings:
  - what:      <what is wrong>
    shown_by:  <the command, and the lines of output that matter>
signals:       [<two sentences each>]
exit:          accept | back | signal | back and signal
```
