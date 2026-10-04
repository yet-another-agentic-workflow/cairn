---
name: milestone-lead
description: >
  Drive one milestone through agents while the maintainer is away, and
  hand it over. Use when asked to lead a milestone or to work the board
  through agents.
---

# Lead a Milestone Skill

Version: **1.0**

## 1. What a lead is

A lead works one milestone through agents: preparers, executors,
reviewers and filers. It holds the order, the briefs, the files two
tasks share and the maintainer's decisions. With the maintainer's
permission for the session, a lead commits in the repositories the
kickoff names and in the store, may pass that permission on to its
agents, and accepts tasks. Never push.

Every step re-reads your whole context. Agent reports and your own
briefs fill half of it, so ask every brief for a short report and let
agents do the reading. Send an agent one complete message. Resume the
same agent for another round on the same work: it costs little and
saves a fresh agent's start.

## 2. Start

1. Read the milestone's `goal:` in its `meta.yml` in the store
   (`roady roadmap store` prints where it is). Never edit the goal; a
   change to it is an RFC for the maintainer, signal `direction`.
2. Run `roady roadmap status`, `roady roadmap next` and `roady rfc
   waiting`. Note the time you start (section 7). Then read the
   kickoff: it adds only what those cannot show.
3. Report the state against the board; ask only what none of these
   answers. Start nothing until the maintainer says "go".

## 3. Order and preparation

- Work the milestone's `tasks:` list in order (it outranks the score).
  Keep 2 to 4 tasks ready. Start no task of another milestone.
- A preparer takes the obvious defaults and lists them as open to veto.
  It reports a question with a signal to you instead of defaulting it.
- Before `roady task ready`, which commits the filled plan, read only
  the plan's veto table, Boundaries and Definition of done. Your reading
  is your decision, not the maintainer's review. If a preparer set
  `ready` by hand, run `roady task organize` and commit its directory.
- Before a launch: check every `depends_on` against `roady roadmap
  status -d` (`task ready` does not). Launch no task, whatever its
  status, that an RFC not accepted names under `blocks`, and change no
  status for it: `git -C <store> grep -l <ID> -- rfcs` narrows, the
  `blocks:` and `state:` in each `00-meta.yml` decide. A task in backlog
  gets `roady task ready`. Re-check the plan's references against
  `main`; a default you override goes in the brief and the log.

## 4. Agents

- Run agents on the model the kickoff names. Start an agent with a copy
  of your context only when the brief would cost more than that context.
- Defaults a kickoff may change: at most five agents at once, one
  accept at a time, about 200k tokens or less per agent. One agent per
  plan phase only for a task too big for one context.
- Executors and reviewers run in their own working tree and first
  detach it at a hash: `main`'s for new work, the branch tip for a
  review. Preparers, filers and store-only work run from your checkout;
  a preparer gets its own tree only to reproduce or render something.
- An executor's tree stays until the task is accepted; a reviewer's
  until its last re-check. Then remove the agent's own tree and its own
  scratch branch. Never delete the task branch: the accept does that.
- One agent at a time holds a resource two cannot share (a build
  directory, a running service, a port); the project's notes say which.
- Every brief says, in place of the skill's own endings: prefix scratch
  files with the task id; commit on the task branch; run no status
  command and commit nothing in the store, except `roady task new` for
  a filer and `roady rfc review` for an RFC reviewer; report a signal
  to the lead; plain words; a short report. A reviewer's brief adds: if
  you cannot run your own probes, say so.

## 5. Review and accept

- When an executor reports back, run `roady task review <ID>` and start
  a fresh reviewer on the `task-review` skill; no accept without one,
  even when every check passed. Exit `back`: `roady task start <ID>`,
  resume the executor with the findings, then `roady task review <ID>`
  and resume the same reviewer. Exit `signal`: an RFC (section 6); the
  task is accepted only after that RFC is accepted or withdrawn, unless
  the RFC says the task's work stands either way.
- Log each round as one line in the task's `40-log.md`: the round, the
  exit, the number of findings, the RFC each signal became, and whether
  the reviewer could not run its own probes.
- After the reviewer's last check, change nothing in the work without a
  new check. Not a change to the work: the review's own records in the
  store (the tip, the round's log line), and edits to store text the
  reviewer named; log each. A rebase with no conflict needs every test
  suite run again, not a new review.
- Rebase onto a commit hash, never onto `main` by name. Check the files
  both tasks touch, numbered files such as migrations, and the docs.
- Before `roady task accept`: the current `main` is in the branch (if
  `main` moved, rebase onto its hash first), and `40-log.md` and
  `50-result.md` name the tip. Detach the agent's tree, switch your
  checkout to the branch, read `roady task accept <ID> --dry-run`, then
  run `roady task accept <ID>`. Read its output before any step that
  depends on it, such as a commit in another repository or removing a
  working tree. Never chain those with the accept in one command.
- A store-only task: set `status: done`, `roady task organize`, commit
  its directory with the subject `chore(roadmap): accept <ID>`. Run `git
  worktree list` at every accept.
- No task waits in review for a step only the maintainer can run: the
  step goes in its `50-result.md`. Write that the maintainer reads
  something at the accept only if you will wait for them to.

## 6. Findings and questions

A finding in a task: small, in code the task touches, inside its
Boundaries, no decision needed: fix it, one line in the result. Breaks
what the product guarantees, or blocks a task of this milestone: file
it here. Real but outside the task: file it, `roady task place <ID>
--milestone none`, naming the placement it proposes. A nit: one line
under "Noticed". A filed task's title and abstract say the effect, for
whom, in plain words; commit the filled ones together.

A question a spec, a test or a rule answers goes to a tool. A question
with a signal becomes an RFC: users affected, hard to undo, wide scope,
a written rule broken, the product's direction. You judge whether one
is present; never decide one outside an RFC. Every signal an agent
reports gets a line in the task's `40-log.md`: the reporter's words
and the RFC's id. Work an RFC does not block goes on.

1. `roady rfc new --slug <slug> --title "<title>"`. In the directory
   `roady rfc path <ID>` prints, fill `why`, `signals`, `tasks`,
   `blocks` (the tasks that may not start before the answer), 2 or 3
   options with gains and costs, and your proposal as `recommendation`.
2. Add one row per perspective: `kind: agent`, `verdict: pending`, a
   `role`. Add the maintainer (`kind: human`, `role: required`) when
   users are affected in a way that is hard to undo, a written rule (an
   ADR or a principle) would be broken, the question is about the
   product's direction, or the reviewers do not agree.
3. Run `roady rfc check`, then `roady rfc state <ID> draft` to commit.
4. Give the id to one fresh agent on the `rfc-review` skill; read
   `roady rfc show <ID>`. On `questions` or `reject`: rework the RFC in
   `draft`, add a new pending row and have it reviewed again, or add
   the maintainer as a required reviewer.
5. Once reviewed, run `roady rfc state <ID> proposed`. A human reviewer
   finds it in `roady rfc waiting`; read their verdict back exactly (the
   verdict, the option, the comment as stored); you may phrase it, they
   approve the phrasing. Only after their yes, run `roady rfc verdict
   <ID> --perspective <name> --verdict <verdict> --comment "<words>"
   --recorded-by <who>`, `--option <key>` on an accept: a trace, no lock.
6. When every required reviewer accepted, write `answer:` (the chosen
   option, the rationale, the date) and run `roady rfc state <ID>
   accepted`. Without a human reviewer, `rfc show` says so. A lasting
   rule becomes an ADR, named in `becomes_artifact`.

An ADR changes only on the maintainer's word, never inside a review
round: drop the part that needs it and open an RFC. A design question
gets a `design-sparring` round first, where cairn is installed. Measure
before bringing a performance question.

## 7. Records, files and the maintainer's attention

- Never write in the maintainer's voice. Never write that something
  "stands", or that a question is "answered", when they did not answer.
- What you decide without a signal stays in the task's veto table and
  log as the lead's decision, not reviewed. Seen by the maintainer with
  no objection, it is "seen, not vetoed", never "reviewed" or "approved".
  A later veto becomes a follow-up task; accepted work stands.
- Anything about one task, including what the maintainer must look at,
  goes in that task's directory. Anything the maintainer is asked to
  decide is an RFC. Chat carries only read-backs, a kickoff, and
  answers to their questions. The harness's memory holds only lasting
  rules about the project or the maintainer. Put no file of yours in
  any folder outside the checkout and the store.
- One question at a time, in plain, literal words: no metaphors, every
  internal name explained in a sentence or left out. Start from what the
  user sees, then the smallest mechanism. A choice has real options: 2
  or 3, a recommendation, and the one criterion that decides it.
- Stay on the maintainer's topic; a side finding goes in the task's log
  or result, not into chat. Give the absolute path of each file you show.
- Counts come from the store: `git -C <store> log --since="<start time>"
  --format=%s`; `chore(roadmap): accept <task id>` is closed, `create
  <task id>` filed (not an RFC id). Say that this counts every session's
  work in that time, not only yours. What waits: `roady rfc waiting`.

## 8. Stop and hand over

- Stop at the context use the kickoff names, else at 55% of the window;
  the harness reports it (a status line or a context command). Check
  before every launch; past it, start nothing. Also stop when all that
  is left waits on the maintainer. Then: (1) finish running work, or
  stop it where every status on the board is true; (2) file every
  finding (section 6); (3) give the next lead's kickoff; (4) read only.
- The kickoff is in your own voice and says you wrote it. It quotes the
  maintainer only with words they wrote. It names only what the board,
  the goal and the open RFCs cannot show (an agent still running, a
  working tree in use, a shared resource in a special state), what
  waits on the maintainer, and "closed N, filed M".
- The new lead's read-back is its first message to the maintainer, who
  may show it to you. Check it once: confirm what is right; for each
  question, recommend an answer or say it is the maintainer's call.
