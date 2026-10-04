# roady rfc

A question a lead puts to the maintainer, as a record in the store: its
options, the reviewers' verdicts and the answer. Installation and the
shape of the tool are in [`../../README.md`](../../README.md); the
overview above this reference is [the toolbox](../toolbox.md).

**An RFC is a question — its options, the reviewers' verdicts and, once
there is one, the answer — and it can stay open. An ADR is a lasting
rule for the product, kept in the project by cairn, and one possible
result of an RFC, which then names it in `becomes_artifact`.** The lead
writes and drives an RFC; the maintainer answers it.

| Command                        | Answers                                |
| ------------------------------ | -------------------------------------- |
| `roady rfc waiting`            | "What waits for me?"                   |
| `roady rfc show <ID>`          | "What is this question, in a minute?"  |
| `roady rfc new`                | "Write down a question, with an id."   |
| `roady rfc path <ID>`          | "Where is that RFC?"                   |
| `roady rfc state <ID> <state>` | "Move it along the flow, and commit."  |
| `roady rfc check`              | "Does every RFC hold to the format?"   |
| `roady rfc perspective <name>` | "Where is that perspective's file?"    |
| `roady rfc review <ID>`        | "Record an agent's verdict, and commit." |
| `roady rfc outcomes`           | "How often did a review change the outcome?" |
| `roady rfc verdict <ID>`       | "Record a verdict in a human's name."  |
| `roady rfc signed`             | "What stands in a human's name?"       |

```sh
bin/roady rfc --help
```

## The record

One directory per RFC under `<store>/rfcs/`, named `<id>-<slug>`, as a
task's is:

```text
rfcs/
  vocabulary.yml              the words signals and perspectives use
  RFC001-keep-deleted-notes/
    00-meta.yml               the header, read against the schema
    10-body.md                the prose: Background, Discussion, Reviews
```

The header's format is the `rfc:` section of the store's own
`schema.yml`: its keys in order, their types, the closed sets, the
option bounds and the flow. A store whose schema has no such section
has no RFCs; every `rfc` command refuses there, naming the key it
looked for.

```yaml
id: RFC001
title: "Keep deleted notes for thirty days"
why: Users lose notes they deleted by mistake.
signals: [users-affected, hard-to-undo]
state: proposed
tasks: [F001]                 # what the question is about
blocks: [F001, F002]          # what waits for the answer
related: [P001]               # any other record id
options:
  - key: A
    summary: Thirty days
    gains: A note deleted by mistake comes back.
    costs: Thirty days of storage per deleted note.
  - key: B
    summary: Forever
    gains: Nothing is lost.
    costs: Storage grows without bound.
    why_not: The storage never shrinks.
recommendation: A
reviewers:
  - perspective: maintainer
    kind: human               # human | agent
    role: required            # required | optional
    verdict: pending          # pending | questions | accept | reject
  - perspective: engineering
    kind: agent
    role: optional
    verdict: accept
    date: 2026-10-04
    comment: |
      A human's comment is their own words, kept in a YAML block so
      their "quotation marks" need no escaping.
  - perspective: user
    kind: human
    role: optional
    verdict: accept
    option: A                 # the option an accept accepts
    date: 2026-10-04
    comment: |
      Thirty days is enough.
    recorded_by: lead         # who wrote the row; a human's verdict needs it
    history:                  # the verdicts it held before, oldest first
    - verdict: questions
      date: 2026-10-02
      comment: |
        Who sees a deleted note?
      recorded_by: lead
answer:                       # chosen, rationale, date once answered
becomes_artifact: []
```

A task waits for an RFC through the RFC's `blocks`, and through nothing
on the task: an edge is written in one direction only, and the board's
commands — `roadmap next`, `status`, the ranking — do not read RFCs.

## The vocabulary

`<store>/rfcs/vocabulary.yml` holds the words `signals` and a reviewer's
`perspective` are compared against, each with one line saying what it
means:

```yaml
signals:
  users-affected: people using the product notice the answer
  hard-to-undo: going back costs more than going forward
  wide-scope: the answer reaches across several parts of the product
  rule-broken: an option breaks a rule the project wrote down
  direction: the answer sets where the product goes
perspectives:
  maintainer: the person who owns the project and answers for it
  user: someone who uses the product
  engineering: the cost of building and keeping the code
  cost: what it costs to run, including the cost of waiting
  vision: where the product is meant to go
```

These ten are the set a store starts with. A signal is an indicator for
the lead's judgement, not a rule: a rename across three slices is still
mechanical. `maintainer` is the human reviewer a lead adds; the other
four are the perspectives an agent reviews from, each with a file in
the project (below).

A word outside it is a warning, never an error: a new word may be the
right one, and the warning is what makes it a decision to add it. A
file that is not there, or a key it does not declare, compares none of
those words, and `rfc check` says so once on stderr rather than once per
RFC.

## Perspectives

A perspective is a short file in the project's repository saying what
one point of view cares about and the questions a review must answer
for it. It belongs to the product — a vision is the product's, not the
board's — so it is versioned with the code, at a fixed place:

```text
doc/perspectives/
  user.md
  engineering.md
  cost.md
  vision.md
```

The name is the file's stem and the word a reviewer row's `perspective`
holds. `maintainer` has no file: a human reviewer reads no instruction
file. Each file has three parts, kept short because a reviewing agent
reads every one an RFC names:

```markdown
# engineering

## Cares about

Two to four lines: what this point of view protects.

## Questions

1. Three to five numbered questions, each answerable from the text of
   an RFC.
```

No checker reads the shape; the fixture project's four files are the
examples a project copies.

**A perspective changes only through an RFC whose required reviewer is
the maintainer, `kind: human`.** What a perspective asks decides what
every later review looks for, so changing one is a decision about the
product, and an agent writing one would be deciding the product's
direction. A project's first set comes the same way: the lead drafts
the files in an RFC, and the maintainer accepts them. No tool enforces
this — the files are ordinary files in the repository, and nothing
stops a commit to them. The rule is the project's, and a review that
finds a perspective changed without its RFC says so.

## Reviews

An RFC is reviewed by one fresh agent, from the perspectives the lead
chose for it. The lead names them by adding one reviewer row each —
`kind: agent`, `verdict: pending`, and a `role` — before handing the
RFC's id to the agent. The agent follows the `rfc-review` skill (`roady
skills path rfc-review`): for each pending agent row it reads that
perspective's file, answers each of its questions in `10-body.md` under
`Reviews`, one heading per perspective —

```markdown
### user (agent) 2026-10-04

1. Option A: a user sees deleted notes for thirty days; B forever.
2. Not relevant: no option changes the order notes are in.
```

— then records its verdict with `rfc review`. One agent reviews from
every perspective: the same model under several instruction files is
less independent than it looks, and one agent per perspective stays
possible later without changing the record. Reviewers who cannot agree
are settled by the lead adding the maintainer as a required reviewer.

## rfc waiting

```sh
bin/roady rfc waiting
```

The maintainer's list: every `proposed` RFC with a reviewer of kind
`human` whose verdict is `pending`, in id order, one line each:

```text
RFC001  blocks 2 tasks  Keep deleted notes for thirty days
RFC006  blocks 1 task   Export notes as plain text
```

A draft is not on it, nor an RFC with no human reviewer, nor one whose
human answered — `questions` included: the RFC is then the lead's to
rework, and back on the list once it is proposed again. Nothing waiting
prints `no proposed RFC waits for a human reviewer` and exits 0. A
header that cannot be read is left out and counted on stderr.

## rfc show

```sh
bin/roady rfc show RFC001
```

One RFC, in an order that never changes, so a reader with little time
knows where to look:

```text
RFC002  Sort the note list by title
why     The list is in creation order, and a user looking for a note reads all of it.
accepted · blocks 1 task · 0 related records

Reviewers
  engineering (agent)  required  accept 2026-10-03
  user (agent)         optional  accept 2026-10-03  Finding a note by title is what the list is for.

Needs attention
  accepted without a human reviewer

Options
  A (rec, chosen)  By title
                   gains  A note is found by its first letter.
                   costs  A note just written is no longer at the top.
  B                By last change
                   gains  What was worked on last is first.
                   costs  A note nobody touched sinks out of sight.
```

| Part            | What it holds                                            |
| --------------- | -------------------------------------------------------- |
| head            | id and title; why; the state, how many tasks it blocks, how many distinct ids `tasks` and `related` name — counts, never ids |
| Reviewers       | `<perspective> (<kind>)`, role, the verdict with the option an accept named and its date, then a last column: on a human's verdict `recorded by "<who>"`, quoted so a name with a comma in it ends plainly; the comment, every line kept under the column it started in; and, on a row that holds earlier verdicts, how many — `rfc signed` lists them |
| Needs attention | only when something does: `accepted` with no human among the reviewers, and each error `rfc check` finds in this RFC. Warnings are not shown |
| Options         | the key, marked `(rec)` and `(chosen)`; the summary; gains and costs under it. `why_not` is in the header, not here |

No text is cut: a long value runs past its column rather than lose its
end. An RFC accepted by agents alone says so in the one place a
maintainer cannot miss, which is what keeps a record from claiming a
review that did not happen.

## rfc new

```sh
bin/roady rfc new --slug keep-deleted-notes \
    --title "Keep deleted notes for thirty days"
bin/roady rfc new --slug keep-deleted-notes --title "..." --dry-run
```

The id is one past the highest RFC number any directory under `rfcs/`
claims, in every working tree and every branch of the store's
repository — the sweep `task new` runs, with the RFC pattern. A gap is
never filled: an id is permanent identity. An RFC directory never
claims a task id, nor a task directory an RFC id.

The header arrives with every key the schema declares, in its order;
only `id`, `title` and `state: draft` are filled, and a list is `[]`.
The body arrives with the title and the schema's headings. A new RFC
therefore has one warning, no options, until the lead writes them.

The directory is committed in the store, alone, as the store's
identity, and the command prints what the commit carried and what it
left, as every roady writer does. Run from a checkout whose
`roady.yml` says `store: ../roadmap`:

```text
RFC005: next free; 1 branch and 2 working trees claim 4 ids
  /home/me/roadmap/rfcs/RFC005-keep-deleted-notes/00-meta.yml  10 fields empty
  /home/me/roadmap/rfcs/RFC005-keep-deleted-notes/10-body.md   3 sections
../roadmap: committed aaf3b80
  carried 00-meta.yml, 10-body.md
  left nothing
next: fill them; roady rfc state RFC005 draft commits the edits, ...
```

A file outside the checkout prints absolute, as `task path` prints
one; the commit line names the store as the task writers' does.

`--dry-run` prints the id and the files and writes nothing.

## rfc path

```sh
bin/roady rfc path RFC003
```

The directory of the RFC with that id, one line. `rfc3` finds `RFC003`.
No directory claiming it, or two, is an error.

## rfc state

```sh
bin/roady rfc state RFC003 proposed
bin/roady rfc state RFC003 draft       # commit the edits, stay a draft
```

The flow is the schema's `rfc: flow: moves:`, which is the maintainer's
RFC process:

| From       | To                                     |
| ---------- | -------------------------------------- |
| draft      | proposed, stale, withdrawn             |
| stale      | draft, withdrawn                       |
| proposed   | accepted, rejected, draft, withdrawn   |
| accepted   | superseded                             |
| rejected, superseded, withdrawn | nothing; they are final   |

`stale` is a draft nobody is working on, set by hand; no time turns an
RFC stale, and nothing lands a recommendation by itself. Working on it
again moves it back to `draft`. `proposed → draft` is for reworking the
options after a reviewer's questions.

A move the table does not list is refused, exit 2, and writes nothing.
So is a move after which the RFC would have an error finding from `rfc
check` — the rules for `accepted` are among them, so accepting without
an answer, or while a `required` reviewer has not said `accept`,
refuses and names the rule:

```text
RFC003 would be accepted with 1 error; it stays proposed
  accepted without an answer
```

Only the RFC's own errors count, any file in its directory: another
RFC's broken header refuses no move of this one.

A move rewrites the one top-level `state:` line — never the whole
header, which would reflow the reviewers' comments — and commits the
RFC's directory alone, as roady, printing what it carried and left. The
state the RFC already has is always a valid move: it commits whatever
was edited in the directory, and is the command a left file names.

## rfc check

```sh
bin/roady rfc check
```

Reads every directory under `rfcs/` against the schema and prints one
line per finding, then a count:

```text
error    rfcs/RFC002-x/00-meta.yml: state 'open' is not one of draft, ...
warning  rfcs/RFC003-y/00-meta.yml: options holds 5; the schema expects 2 to 4
3 RFCs read: 1 error, 1 warning
```

| Kind    | Rule                                                           |
| ------- | -------------------------------------------------------------- |
| error   | `state`, a reviewer's `kind`, `role` or `verdict` outside its set |
| error   | a key the schema requires is missing, or one it does not declare is there; the same for an option's, a reviewer's and the answer's keys |
| error   | a date that is not `YYYY-MM-DD`                                |
| error   | two options with one key; a `recommendation` or `answer.chosen` naming no option |
| error   | a task id in `tasks` or `blocks` with no directory under `tasks/` |
| error   | an `id` its directory does not start with; an id two directories claim |
| error   | `accepted` without an `answer`, with an empty `answer.chosen`, `rationale` or `date`, or with a `required` reviewer — human or agent — whose verdict is not `accept` |
| error   | a `kind: human` row, or an entry of its `history`, with a verdict other than `pending` and no `recorded_by` — only where the schema declares `recorded_by` |
| error   | `accepted` with an `answer.chosen` that is not the `option` of every `required` human accept — only where the schema declares `option`; a reviewer's `option` naming no option of the RFC |
| error   | a header that will not parse; the other RFCs are still read    |
| error   | no `10-body.md` beside the header                              |
| warning | a signal or a perspective outside the vocabulary               |
| warning | fewer than 2 or more than 4 options                            |
| warning | one id named twice in `tasks`, `blocks` or `related`; `show` and `waiting` count it once |

Exit 0 with warnings alone, 2 with any error, 1 when the check could
not run — no `rfc:` section, a vocabulary file that is not a mapping,
or a key in it that is not a mapping of word to meaning.

The board is read as the directory names under `tasks/`, in every tier.
A store with no task at all still answers: every task id an RFC names
is then not on the board.

It reads no prose and no history. A `state` edited by hand and one
`rfc state` wrote look the same to it; it says what the header says now.
`task check` and the pre-commit hook do not run it: a store whose schema
has no `rfc:` section would fail every commit.

## rfc perspective

```sh
bin/roady rfc perspective engineering
```

The absolute path of `doc/perspectives/<name>.md` in the working
directory's repository, one line, from the root or any directory under
it. A name with no file is an error naming the files there are:

```text
error: no perspective 'security': doc/perspectives/security.md is not there; doc/perspectives holds cost, engineering, user, vision
```

Perspectives are the product's, so a working directory in no repository
— a store on its own — is refused rather than answered from the store.
The `rfc-review` skill names this command and never the path, so the
place can move without editing the skill.

## rfc review

```sh
bin/roady rfc review RFC003 --perspective user --verdict questions \
    --comment "Answer 2: nothing tells a user a note is kept 30 days."
```

Fills the one pending agent row of that perspective: the verdict, the
comment and today's date. The comment is written as a YAML block (`|`),
so quotation marks, colons and line breaks read back as given; it names
the answer that decided the verdict. An accept may name the option it
accepts with `--option <key>`; for an agent it is optional. The command
commits the RFC's
directory alone, as roady — the reviewer's entry in `10-body.md` rides
in the same commit — and prints what it carried and left:

```text
RFC003: user (agent) pending -> questions
  git -C ../roadmap commit -- rfcs/RFC003-colour-a-note
../roadmap: committed 977489b
  carried 00-meta.yml, 10-body.md
  left nothing
```

It refuses, exit 2, and writes nothing when:

| Refused                    | Why                                       |
| -------------------------- | ----------------------------------------- |
| the row is a human's       | a verdict in a human's name is not an agent's to give; this command is the guard, not a line in the skill |
| the row has a verdict      | an earlier `reject` stays in the header, which is what `rfc outcomes` reads; a second review needs a new pending row from the lead |
| no pending agent row of that perspective, or two | the lead names the perspectives; the agent adds no row and does not choose between two |
| the RFC is not `draft` or `proposed` | an answered or closed question is not reviewed |
| the verdict is `pending` or outside the set | a review gives `questions`, `accept` or `reject` |
| the comment is empty       | the comment is what a reader of `rfc show` sees |
| `--option` on `questions` or `reject`, or naming no option of the RFC | only an accept names an option |
| the RFC would have an error finding after the write | the checker's errors are the one rule set, as for `rfc state` |

The verdict needs more than a one-line edit, so the `reviewers:` block
is written anew and every line before and after it is left as it was.
The file is then read back: a header whose values differ from the
planned one anywhere but that row is refused and not written. A comment
line inside the block (`  # ...`) would be lost by the rewrite, so it is
refused too; one above the block is kept.

Nothing checks `10-body.md`: an empty review passes every command. The
skill's per-question answers are the defence, and `rfc outcomes` is
where empty reviews show.

## rfc outcomes

```sh
bin/roady rfc outcomes
```

Whether agent reviews stay is decided by a count, not by an opinion.
One line per reviewed RFC, in id order, then the two numbers:

```text
RFC001  changed    agent reject: user
RFC002  changed    answer B, recommended A
RFC004  unchanged
3 reviewed · 2 changed
```

| Word      | Exactly                                                      |
| --------- | ------------------------------------------------------------ |
| reviewed  | an RFC, in any state, with at least one agent row whose verdict is not `pending` |
| changed   | a reviewed RFC with an agent row at `reject`, or with an `answer` whose `chosen` is not empty and differs from a non-empty `recommendation`; both on one RFC count it once, and the line names both |
| unchanged | every other reviewed RFC: `accept` and `questions` with no answer, or with the answer the recommendation named |

An RFC with no agent row, or only pending ones, cannot show what a
review did and is in neither number. A human's `reject` alone does not
make an RFC changed: the count is about the agents' reviews.

It reads the headers as they are now. That makes it a lower bound: a
recommendation the lead changed after an agent's `questions` reads as
the recommendation the answer agreed with, because the header keeps no
history. A header that cannot be read is named on stderr and not
counted; the others are. It writes nothing and exits 0.

## What `human` in a record guarantees

**`kind: human` is a trace, not a lock.** It says the verdict stands in
a person's name. It does not prove the person typed it: nothing in a
file can, and the maintainer wants an agent to phrase a verdict for
them. What it guarantees is that a verdict claimed for a human is never
silent. The lead reads the exact row back to the maintainer and writes
it only after their yes. The row says who wrote it, in `recorded_by`;
a human's accept names the option it accepts, in `option`, and an
accepted RFC must choose that option, so an answer cannot put a choice
in a human's name they did not make. Every verdict ever recorded stays:
a re-answer keeps the earlier one. The commit's subject says the
verdict was recorded in a human's name and by whom, and `rfc signed`
lists every verdict standing in a human's name, so the maintainer can
read them in one place. It guards against overclaiming, not against
forgery: anyone who can commit to the store can write any row.

The checks hold where the store's schema declares the key. `rfc check`
makes a human's verdict without `recorded_by` an error, and an accepted
RFC whose answer is not the option a required human accepted, only
where the schema's `reviewer:` declares `recorded_by` and `option`. A
store whose schema predates them is not asked — it could not write the
keys without an unknown-key error — and `rfc check` and `rfc signed`
say so once on stderr:

```text
note: schema.yml's rfc reviewer declares no recorded_by and no option; who recorded a human's verdict and the option a human's accept names are not checked
```

In such a store `rfc verdict` refuses: the row it would write carries
`recorded_by`, which that schema does not declare.

## rfc verdict

```sh
bin/roady rfc verdict RFC003 --perspective maintainer --verdict accept \
    --option A --comment "Six colours, as recommended." --recorded-by lead
bin/roady rfc verdict RFC003 --perspective maintainer \
    --verdict questions --comment "Which six?" --recorded-by maintainer
```

Fills the one `kind: human` row of that perspective: the verdict, the
option an accept accepts, the human's words, today's date and who
recorded it. An accept needs `--option`, one of the RFC's option keys;
`questions` and `reject` take none. The words are written as a YAML
block, so quotation marks, colons, a `#` and several lines read back as
they were said. The RFC's directory is committed alone, as roady, under
a subject naming in whose name and by whom:

```text
RFC003: maintainer (human) questions -> accept A, recorded by "lead"
  questions 2026-10-02 is kept in the row's history
  git -C ../roadmap commit -- rfcs/RFC003-colour-a-note
../roadmap: committed 4c1d0e2
  carried 00-meta.yml
  left nothing
```

```text
chore(roadmap): record maintainer verdict on RFC003 in a human's name, by lead
```

Every verdict ever recorded stays: a re-answer keeps the earlier one. A
human's row may already hold a verdict — a maintainer who asked
`questions` answers again once the RFC is proposed again — and the
verdict it held (`verdict`, `option`, `comment`, `date`, `recorded_by`)
moves into the row's `history:` list, oldest first, before the new one
is written:

```yaml
  - perspective: maintainer
    kind: human
    role: required
    verdict: accept
    option: A
    date: 2026-10-04
    comment: |
      Six colours, as recommended.
    recorded_by: lead
    history:
    - verdict: questions
      date: 2026-10-02
      comment: |
        Which six?
      recorded_by: maintainer
```

It refuses, exit 2, and writes nothing on: an agent's row (`rfc review`
writes those); no human row of that perspective, or two of them; an
empty `--recorded-by` or comment; an accept with no `--option`, an
option on `questions` or `reject`, or an option the RFC does not have;
a verdict of `pending` or outside the set; an RFC that is not `draft`
or `proposed`; and a write after which the RFC would have an error. The
`reviewers:` block is rewritten as `rfc review` rewrites it, and read
back before anything is written.

## rfc signed

```sh
bin/roady rfc signed
```

Every verdict standing in a human's name, across every RFC — the
current one of each human row and every earlier one its `history`
keeps — newest first, one line each. Every verdict ever recorded
stays: a re-answer keeps the earlier one.

```text
2026-10-04  RFC003  Let a user colour a note  maintainer  accept A              recorded by lead
2026-10-02  RFC003  Let a user colour a note  maintainer  questions  earlier    recorded by maintainer
2026-10-01  RFC004  Share a note by link      maintainer  questions             recorded by lead
```

The columns are the date, the RFC's id and title, the perspective, the
verdict with the option the human's own accept named — never one taken
from the answer, which is the lead's — `earlier` on a verdict a later
one on the same row replaced, and who recorded it: `(not said)` for a
row written before `recorded_by` existed, which `rfc check` reports
where the schema declares the key. A column empty on every line is left
out. On one date the current verdict comes before the earlier ones. A
human row still `pending` is not listed, nor is any agent's. Nothing
listed prints `no verdict is recorded in a human's name`. It writes
nothing and exits 0.
