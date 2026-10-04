# Who owns a claim, and who decides

**Date** 2026-10-04 · **Area** `process`

The session began as the design-sparring round for F081 — a command that
runs a plan's gate lines when the plan is written — and dropped that
direction. Running the gate earlier wins little: work landing between
preparation and execution still moves the tree, and the executor loses
the one baseline taken the moment before its own edits. The friction
F081 collected is the symptom of a contract that asks the preparer to
decide, without the information, what the executor's proof will be. The
question widened from there to who owns which claim, and from that to
who decides at all.

---

## Three scopes, three owners

A done gate today mixes claims that differ in owner and lifetime:

```yaml
product_guarantee:
  example:  "the trash never loses a note"
  owner:    the maintainer, through the spec
  lifetime: the product's
  proven:   by the project's tests and checks, in a language with real
            semantics
lasting_structural_rule:
  example:  "trash does not depend on NoteService"
  owner:    a decision record, the architecture
  lifetime: the product's
  proven:   by arch check or a guard — imports, not text. Never by a task
task_intent:
  example:  "after this task, trash no longer uses NoteService"
  owner:    whoever created the task; the maintainer settles it
  lifetime: until the task lands
  proven:   by evidence the executor chooses after the change, which the
            reviewer judges
preparers_prediction:
  example:  "grep NoteService lib/notes/trash   # nothing"
  owner:    the preparer
  lifetime: until the executor starts
  proven:   by nothing; it is an assumption, and breaking one is normal
```

The gate put the fourth in the place of the third: a prediction about
the shape of a diff, made under uncertainty and enforced as pass or
fail. Every recurring shape in F081's evidence (the grep that finds the
explanation, the wrapped phrase, the line already true on the base, the
moving diff base, the new file `git status` hides) is a prediction
meeting a tree its author could not see.

A test in the project that checks "something is gone" is no fix either:
it writes the history of a task into the code base, whose tests are
about what the product guarantees.

## The evidence contract

```yaml
preparer:  writes the plan, and its assumptions as assumptions
executor:  checks the assumptions at its own start, against its own tree;
           a broken one is a log line, not an escalation. After the
           change, gives evidence for the intent — any number of
           commands, tests or readings, one serving several criteria or
           several serving one
reviewer:  judges whether the evidence shows the intent; runs its own
           checks, or asks the executor for more evidence or an
           explanation
criteria:  the only task-level contract; they say what is different,
           never how it is proven, and are renegotiated with their owner
product:   its own checks stay mechanical; which ones run follows from
           what the diff touched, decided at the end
```

## Who decides: agency

Tools and models carry no agency: no outcome of their decisions affects
them. The maintainer carries the product's agency, and the users are
the ones it lands on. Hence a routing:

```text
question ─▶ answerable by a spec, a test or a rule? ── yes ─▶ a tool
              │ no
              ▼
            needs agency: vision, preference, risk, money? ── yes ─▶ the maintainer
              │ no
              ▼
            an agent decides, the record says an agent did, and it stays cheap to undo
```

```yaml
deterministic: product guarantees, long-standing guards; fails on the fuzzy
models:        task intent, evidence, judgement; drifts, sounds sure when
               it is not, loses the long trajectory
human:         vision, preference, risk; the scarcest resource there is
partial_zone:  principles with exceptions — a rule too strict makes
               friction an intelligent actor would route around; a model
               granting the exception wrongly creates drift the next
               reader takes as precedent. The exception is written down
               beside the rule, with its why
```

## The bottlenecks, and what the workflow optimises today

```yaml
bottlenecks: [maintainer time, maintainer cognitive load,
              maintainer money, model context (what is relevant, just in
              time), model time (throughput, cost)]
observed:    one night of a lead session left 5 decisions, 35 filed
             tasks and the defaults of 20 veto tables (3–10 items each).
             The veto tables went unread, and records then said they
             had passed the maintainer
```

The workflow is built around agent throughput; the design target is the
maintainer's attention. A record claiming a review that did not happen
is worse than one saying "default taken, not reviewed".

## Why review is hard

```yaml
volatility:  main and the spec move under the task
uncertainty: the reviewer reads what the criterion says, not what its
             author meant
complexity:  what is relevant to the change lies outside its context
ambiguity:   a criterion with two readings, or a product question it has
             no agency to settle
```

A reviewer is steered by a lead, which is a model too, often with the
maintainer away. Three exits rather than two: accept; back to the
executor (evidence, explanation); hold for the owner, with the ambiguity
said in two sentences, without stopping the rest.

## The gap: a channel between lead and maintainer

roady is optimised for agents, rightly. What passes between a lead and
the maintainer — decisions owed, defaults taken, holds, direction
checks — has no durable home: it lives in task files the maintainer
should not have to read, and in a long session's memory that is
cleaned up afterwards. `roadmap status -d | grep v0` is the maintainer
building that view by hand, over a board too large to understand.

What the maintainer's way of working asks of it:

```yaml
options_pruned_by_someone_else: at most three per decision, with a
                                recommendation and the one criterion
                                that decides it
a_mechanism_not_an_intention:   each decision carries a default and a
                                date; unanswered, the default lands and
                                is recorded as not reviewed; a veto
                                stays possible
the_door_shut_on_curiosity:     the default view is the big picture —
                                milestone, direction, what is owed;
                                details behind it, so a detail found is
                                filed rather than fixed on the spot
```

## Settled: an RFC is the record between a lead and the maintainer

A question that needs more than one session's judgement becomes an RFC,
a record of its own in the roadmap store beside the tasks. The name and
the status flow come from the RFC process the maintainer runs at work.
"Decision" was tried first and dropped: cairn already calls ADRs
decisions, and the two were confused within the hour.

```yaml
rfc: a question, its options and its answer. It can be open
adr: a lasting rule for the product; one possible result of an RFC
```

An agent never chooses between them. It opens an RFC when a signal is
present; if the answer creates a lasting rule, the ADR is written as
today and the RFC names it.

```yaml
when:    a signal is present — users affected, hard to undo, wide scope,
         a written rule broken, the direction of the product. Signals
         are indicators, not rules: a rename across three slices is
         still mechanical. The lead judges, and the judgement is what
         gets reviewed
who:     the lead writes and drives it. Preparers and executors open
         none; they report a signal to the lead. Everything without a
         signal stays in the task's veto table and log
header:  typed, read against a schema by a checker, as ADRs are
body:    prose — background, discussion, one dated entry per reviewer
```

```yaml
id:               RFC<n>, allocated by roady
title:            one line, in the words of whom it matters to
why:              one sentence: why it matters, and to whom
signals:          list; a preferred vocabulary, a new word is a warning
state:            draft | proposed | accepted | rejected | superseded
                  | stale | withdrawn      # closed set; no time limits
tasks, blocks:    task ids on the board
related:          any record id
options:          key, summary, gains, costs; optional why_not.
                  2–3 is the default; under 2 or over 4 is a warning.
                  Options found in sparring are added to the list
recommendation:   an option key
reviewers:        list of
  perspective:    maintainer, user, engineering, cost, vision, …
  kind:           human | agent
  role:           required | optional
  verdict:        pending | questions | accept | reject
  comment, date:  stored as a YAML block, so quotation marks in it
                  need no escaping
  recorded_by:    who wrote a human's row. An agent may phrase the
                  maintainer's verdict; it reads the row back to them
                  and writes it only after their yes
answer:           chosen (an option key), rationale, date
becomes_artifact: ids where the artifact has one, repository paths
                  where it does not
```

```yaml
across_fields:
  - accepted needs an answer, and every required reviewer's accept
  - reviewers who cannot agree: the lead adds the maintainer as required
maintainers_list: the proposed RFCs whose human verdict is pending,
                  computed from the store, never narrated
honest_by_shape:  an RFC accepted without the maintainer shows no human
                  among its reviewers
a_trace_no_lock:  nothing proves a human wrote a human's row: agents
                  work in the maintainer's terminal. What went wrong in
                  the reported sessions was overclaiming, not forgery,
                  so the guard is the read-back, the recorded_by field,
                  and one list of everything recorded in their name
```

A perspective is a short file in the project saying what that
perspective cares about (cost includes the cost of delay). It changes
only through an RFC the maintainer reviews. One fresh agent reviews an
RFC from all the perspectives chosen for it and writes one row each;
the same model under several instruction files is less independent
than it looks, and one agent per perspective stays possible without a
change to the record. The retro counts how often a review changed an
outcome, which decides whether reviews stay.

Shown to the maintainer, always in the same order: title, why, the
counts of blocked tasks and related records (no ids), a table of
reviewers (role, verdict with its date, comment), a table of options
with the recommendation marked in it. One short extra section between
the two tables only when something needs their attention.

The current focus of a run of leads is the milestone's `goal:`, which
exists; the product's vision is a perspective file. No third place.

## Rejected

```yaml
gate_run_by_the_preparer: "loses the executor's own baseline; drift
                           still happens, unseen"
gate_tool_as_filed:       "builds a tool for a contract that should go"
fewer_greps_more_tests:   "encodes a task's history in the product's
                           tests, and loads the review, the bottleneck"
a_third_prose_rule:       "two sharpenings did not hold (P003)"
a_default_that_lands_at_a_date: "dangerous for some questions, and the
                           maintainer's pace on a side project is uneven"
a_list_of_lead_decisions_to_read_afterwards: "a full review again"
every_decision_recorded:  "the veto tables, one by one, in a second place"
one_agent_per_perspective_from_the_start: "cost before any evidence of
                           value; the record allows it later"
a_reviewer_role_of_fyi:   "nothing to inform: a perspective changes only
                           through its own RFC"
```

---

```yaml
Outcome:
  principles: []
  decisions:  []
  tasks:      [F083, F084, F085, F081]
  still_open:
    - "Whether 'a record never claims a review that did not happen'
       becomes a principle, beyond the RFC's shape enforcing it."
    - "Whether a human's verdict needs a real lock, such as a hardware
       key only the maintainer holds, if the trace proves too weak."
    - "How a perspective file develops over time, and what feeds it
       back, beyond an RFC that changes it."
    - "What a reviewer of a task needs to carry the weight, beyond the
       three exits."
    - "The role set: other kinds of leads, teams of agents, the roles
       the maintainer holds alone today; which model a lead needs."
    - "Where the maintainer's own stack of interrupted work is written
       down. Not a perspective file; perhaps the store."
    - "Whether the task header's dimensions (impact, confidence,
       consistency) belong on RFCs instead."
    - "How the chat between lead and maintainer could be better than
       text and tables; the models draw diagrams badly."
    - "How Claude Code's ultracode frames multi-agent review, and what
       this design can learn from it."
```
