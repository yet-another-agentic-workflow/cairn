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
  hard-to-undo: going back costs more than going forward
perspectives:
  maintainer: the person who owns the project and answers for it
```

A word outside it is a warning, never an error: a new word may be the
right one, and the warning is what makes it a decision to add it. A
file that is not there, or a key it does not declare, compares none of
those words, and `rfc check` says so once on stderr rather than once per
RFC.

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
| Reviewers       | `<perspective> (<kind>)`, role, verdict and its date, the comment; every line of a comment kept, under the column it started in |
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
