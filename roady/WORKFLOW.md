# One task, start to finish

The whole loop, in order. A task begins as an idea and ends merged into
`main` and archived on the board.

**Two repositories are in play throughout.** The code is yours and you
commit it; the store is the board and roady commits it, as itself,
limited to the one task's directory — and, for `task place`, to the
milestone lists it changed — because several worktrees share one store
and another agent may be writing its own task in the same second.
Every command that writes the store says what its commit carried and
what it left uncommitted, so the column below can be checked against
the command's own output.

| Command | Who | What it does | What it leaves | Where to run it | More |
| --- | --- | --- | --- | --- | --- |
| `git merge --ff-only main` | you | Brings the worktree level before any work starts | a worktree that can cut a branch accepting will land | the agent worktree, on its own branch | [Worktrees](#worktrees) |
| `/cairn:task-create <idea>` | you → agent | Mints the id, writes the task and places it in a milestone | the skeleton **committed** by `task new`; the fields and the milestone's order **committed** by `task place`, the skill's last step; the description **uncommitted**, until `task ready` | any worktree, any branch | [skill](skills/task-create.md) · [task new](doc/reference/task.md#task-new) · [task place](doc/reference/task.md#task-place) |
| `/cairn:task-prepare <ID>` | you → agent | Closes the questions and writes the plan | a description and a plan on disk, **uncommitted** — your review gate | any worktree, any branch | [skill](skills/task-prepare.md) |
| `roady task ready <ID>` | you | Says you have read the plan | status `ready`, in the working set, committed with the description and the plan | any worktree, any branch | [transitions](doc/reference/task.md#the-transition-commands) |
| `/cairn:task-execute <ID>` | you → agent | Cuts `<type>/<ID>-<slug>` from `main` and does the work | a branch carrying the work, `40-log.md` and `50-result.md` written | **the worktree that will do it** | [skill](skills/task-execute.md) |
| `roady task start <ID>` | agent | Says the task is being worked — the skill's first act after cutting the branch, and the way back from `review` | status `in-progress`, in the working set, committed; nothing for the pre-commit hook to report about it | same worktree | [transitions](doc/reference/task.md#the-transition-commands) |
| `roady task review <ID>` | agent | Puts the task up for review — the agent's own last act | status `review`, records committed — the task's whole directory, `40-log.md` and `50-result.md` included; the board says there is something to look at | same worktree | [transitions](doc/reference/task.md#the-transition-commands) |
| `/cairn:task-review <ID>` | you → agent | A fresh agent, not the one that wrote the change, judges the evidence against the criteria and runs its own checks | a report to you: accept, back to the executor with findings, or a question only you can answer; no file, no status change | the worktree holding the change, read only | [skill](skills/task-review.md) |
| `git commit` | you | Commits the code, from the message the agent proposed | a clean tree, which accepting requires | same worktree, on the task's branch | — |
| `roady task accept <ID>` | you | Merges, records, archives and tidies the branch; where `main` already holds the work, `--sha <repo>@<hash>` records it and merges nothing | merged into `main`, archived with every record the task's directory holds, branch gone, worktree back on its own — or, for work already on `main`, archived and nothing else moved | same worktree, still on the task's branch | [task accept](doc/reference/task.md#task-accept) |
| `git merge --ff-only main` | you | Brings the *other* worktrees level | worktrees ready for the next task | each other worktree | [Worktrees](#worktrees) |

The first four rows touch only the store, so where you stand does not
matter. From `/cairn:task-execute` the worktree is the point.


## Worktrees

Several checkouts of one repository, each sitting on a branch named
after its directory — `agent1` in `…/agent1`. `task-execute` cuts the
task's branch from `main` inside one of them, and accepting puts that
worktree back on its own branch and deletes the merged one.

**Everything is a fast-forward, or it is refused.** Two rules follow:

- **Start level with `main`.** A branch cut from a stale `main` is one
  accepting will not land, and you find out at the end rather than the
  start.
- **Keep the home branch clean.** If `agent1` carries commits of its
  own, the worktree cannot be fast-forwarded back onto `main` and
  accepting refuses — with the reason and what to do.

## Things that look like errors and are not

```text
nothing to commit; F060 is already ready and its files are unchanged
```

An answer, exit 0. Re-running a transition after a round of edits is
ordinary.

```text
F060 is ready, not review
the branch is behind main by 2
  it cannot fast-forward onto main …; rebase it first: git rebase main
```

Every reason that applies, on stderr, exit 2 — and nothing written.
Refusals are answered before the first write, so a task roady will not
accept is left exactly as it found it.

## Where the rest is written down

- [`doc/toolbox.md`](doc/toolbox.md) — every command, and the question
  it answers
- [`doc/reference/task.md`](doc/reference/task.md) — the `task` group in
  full: the transitions, the landing, and what each refuses
- [`README.md`](README.md) — what roady is, the configuration, the store
- `roady skills list` — the procedures an agent follows, by name;
  `roady skills path <name>` prints one
