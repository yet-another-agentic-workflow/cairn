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

Agents do every read, write and build. Every step of an agent, yours
included, re-reads its whole context: tool output in yours costs money
and makes you lose track. Send an agent one complete message, not
several. Resuming an agent after a long wait writes its whole context
into the cache again: resume only for a round on the same work.

## 2. Start

1. Read the milestone's `goal:` in its `meta.yml` in the store
   (`roady roadmap store` prints where it is). Never edit the goal; a
   change to it is an RFC for the maintainer, signal `direction`.
2. Run `roady roadmap status`, `roady roadmap next` and `roady rfc
   waiting`. Note the store's HEAD commit (section 8). Then read the
   kickoff: it adds only what those cannot show.
3. Report the state against the board; ask only what none of these
   answers. Start nothing until the maintainer says "go".

## 3. Order and preparation

- Work the milestone's `tasks:` list in order (it outranks the score).
  Keep 2 to 4 tasks ready. Start no task of another milestone.
- A preparer takes the obvious defaults and lists them as open to veto.
  It reports a question with a signal to you instead of defaulting it.
- Before `roady task ready`, read only the plan's veto table, its
  Boundaries and its Definition of done. Your reading is your decision,
  not the maintainer's review. If a preparer set `ready` by hand, run
  `roady task organize` and commit the task's directory in the store.
- Before a launch: check every `depends_on` against `roady roadmap
  status -d` (`task ready` does not). Re-check the plan's references
  against the current `main`. Run `roady task ready` on a task still in
  backlog. A default you override goes in the brief and the task's log.

## 4. Agents

- Run agents on the model the kickoff names. Start an agent with a copy
  of your context only when the brief would cost more than that context.
- Defaults a kickoff may change: at most five agents at once, one
  accept at a time, about 200k tokens or less per agent. One agent per
  plan phase only for a task too big for one context.
- Executors and reviewers run in their own working tree and first
  detach it at a hash: `main`'s for new work, the branch tip for a
  review. Preparers read from your checkout, in a tree of their own
  only to reproduce or render something. Filers and store-only work run
  from your checkout: `roady task new` needs a checkout beside the store.
  Resume the same executor or reviewer for a second round, a rebase, or
  after a stop on a spending limit; keep a reviewer's tree until its
  re-check.
- One agent at a time holds a resource two cannot share (a build
  directory, a running service, a port); the project's notes say which.
- Every brief says, in place of the skill's own endings: prefix scratch
  files with the task id; commit on the task branch; leave `roady task
  ready`, `roady task review` and every store commit to the lead; report
  a signal to the lead; write for the maintainer in plain words. A
  reviewer's brief adds: if you cannot run your own probes, say so.

## 5. Review and accept

- When an executor reports back, run `roady task review <ID>` and start
  a fresh reviewer on the `task-review` skill. No accept without one,
  even when every check of the task passed. Exit `back`: run `roady task
  start <ID>`, resume the executor with the findings, then the same
  reviewer for the re-check. Exit `signal`: judge it as in section 6.
- Log each round as one line in the task's `40-log.md`: the round, the
  exit, the number of findings, what you did with each signal, and
  whether the reviewer could not run its own probes.
- After the reviewer's last check, change nothing in the work without a
  new check. The exceptions, each logged: a rebase with no conflict
  after which the full test suites ran again; an edit to store text the
  reviewer itself named.
- Rebase onto a commit hash, never onto `main` by name. Check the files
  both tasks touch, numbered files such as migrations, and the docs.
- Before `roady task accept`: the current `main` is in the branch (if
  `main` moved, rebase onto its hash first), and `40-log.md` and
  `50-result.md` name the tip. Detach the agent's tree, switch your
  checkout to the branch, read `roady task accept <ID> --dry-run`, then
  run `roady task accept <ID>`. Read its output before any step that
  depends on it, such as a commit in another repository or removing a
  working tree. Never chain those with the accept in one command.
- A store-only task: set `status: done`, run `roady task organize`, and
  commit its directory in the store. After each agent's report, remove
  its working tree and branch; run `git worktree list` at every accept.
- No task waits in review for a step only the maintainer can run: the
  step goes in its `50-result.md`. Write that the maintainer reads
  something at the accept only if you will wait for them to.

## 6. Findings and questions

A finding met in a task: small, in code the task touches, inside its
Boundaries, needing no decision: fix it in the task, one line in the
result. Breaks what the product guarantees, or blocks a task of this
milestone: file it in this milestone. Real but outside the task: file
it in no milestone (`roady task place <ID> --milestone none`) and name
the placement it proposes. A nit: one line under "Noticed" in the
result. A filed task's title and abstract say the effect, and for whom,
in plain words from its main stakeholder's side. `roady task new`
commits each skeleton; commit the filled ones together in the store.

A question goes to a tool when a spec, a test or a rule answers it; to
the maintainer when it needs vision, preference, risk or money;
otherwise you decide it, and the record says you did.

- A signal: users affected, hard to undo, wide scope, a written rule
  broken, the direction of the product. You judge whether one is
  present. A question without one stays in the task's veto table and
  log; a veto that comes later becomes a small follow-up task, and
  accepted work stands.
- Every signal an agent reports gets one entry in the task's
  `40-log.md`: the reporter's words, then the RFC's id, or "decided by
  the lead" and the reason no RFC was opened.
- A question with a signal becomes an RFC that you write and drive:
  1. `roady rfc new --slug <slug> --title "<title>"`. In the directory
     `roady rfc path <ID>` prints, fill `why`, `signals`, `tasks`,
     `blocks` (the tasks that wait; nothing else does), 2 or 3 options
     with gains and costs, and a recommendation.
  2. Add one row per perspective: `kind: agent`, `verdict: pending`, a
     `role`. Add the maintainer (`kind: human`, `role: required`) when
     the question needs the maintainer or the agent reviewers disagree.
  3. Run `roady rfc check`, then `roady rfc state <ID> draft` to commit.
  4. Give the id to one fresh agent on the `rfc-review` skill. Read
     `roady rfc show <ID>`, then run `roady rfc state <ID> proposed`.
- A human's verdict: read the exact row back to the maintainer (the
  verdict, the option, the comment as it will be stored). You may phrase
  it; they approve the phrasing. Only after their yes, run `roady rfc
  verdict <ID> --perspective <name> --verdict <verdict> --comment
  "<words>" --recorded-by <who>`, with `--option <key>` on an accept. It
  is a trace, not a lock: `roady rfc signed` is what the maintainer
  reads to check what stands in their name.
- To close an RFC, write its `answer:` (chosen option, rationale, date)
  and run `roady rfc state <ID> accepted`. A lasting rule becomes an ADR,
  named in `becomes_artifact`.
- An ADR changes only on the maintainer's word, never inside a review
  round: drop the part that needs it and open an RFC. A design question
  gets a `design-sparring` round first, where cairn is installed.
  Measure before bringing a performance question.

## 7. Records and files

- Never write in the maintainer's voice. Never write that something
  "stands", or that a question is "answered", when they did not answer.
- What the maintainer did not read is your decision: "lead's decision,
  not reviewed". A decision you take with a signal present is recorded
  as yours; if the maintainer saw it and did not object, the record says
  "seen, not vetoed", never "reviewed" or "approved".
- Scratch files go in the session's scratch directory, prefixed with the
  task id. Anything about one task, including what the maintainer must
  look at, goes in that task's directory. What passes between you and
  the maintainer is an RFC. The harness's memory holds only lasting
  rules about the project or the maintainer. Put no file of yours in any
  folder outside the checkout and the store.

## 8. The maintainer's attention

- One question at a time, in plain, literal words: no metaphors, every
  internal name explained in a sentence or left out. Start from what the
  user sees, then the smallest mechanism. A choice has real options: 2
  or 3, a recommendation, and the one criterion that decides it.
- Stay on the maintainer's topic; a side finding goes in the task's log
  or result, not into chat. Give the absolute path of each file you show.
- Counts come from the store, never from memory. In `git -C <store> log
  --format=%s <HEAD at your start>..HEAD`, count `chore(roadmap): accept
  <task id>` (closed) and `chore(roadmap): create <task id>` (filed);
  skip `create` with an RFC id. List the ids; drop any another session
  made. What waits on the maintainer: `roady rfc waiting`.

## 9. Stop and hand over

- Stop at the context use the kickoff names; with none, at 55% of the
  context window. Check it before every launch; past it, start nothing.
  Also stop when everything left waits on the maintainer. Then:
  (1) finish running work, or stop it where every status on the board
  is true; (2) file every finding as in section 6; (3) give the
  maintainer the next lead's kickoff; (4) go read-only.
- The kickoff is in your own voice and says you wrote it. It quotes the
  maintainer only with words they wrote. It names only what the board,
  the goal and the open RFCs cannot show (an agent still running, a
  working tree in use, a shared resource in a special state), what
  waits on the maintainer, and "closed N, filed M".
- Check the new lead's read-back once: confirm what is right; for each
  question, recommend an answer or say it is the maintainer's call.
