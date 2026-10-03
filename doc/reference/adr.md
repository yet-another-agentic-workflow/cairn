# cairn adr

Queries over the decisions in `doc/adr/` and the principles in
`doc/principles/`. **No command here writes** — not a record, not the
index, and not the audit ledger it reads. Installation and the shape of
the tool are in [`../../README.md`](../../README.md).
The overview above this reference is [the toolbox](../toolbox.md).

| Command                 | Answers                                        |
| ----------------------- | ---------------------------------------------- |
| `cairn adr for`         | "Which decisions bind this path?"              |
| `cairn adr graph`       | "What does this record point at, and what points at it?" |
| `cairn adr rests-on`    | "What is built on this claim?"                 |
| `cairn adr check`       | "Is the graph still well-formed?"              |
| `cairn adr list`        | "What is there?" (a line each, or the index table) |
| `cairn adr audit`       | "What still has to be judged for meaning?"     |

```sh
bin/cairn adr --help
```

Every command takes `--json`. No command takes a corpus directory: the
records are this repository's, `for` and `check` join them against the
files this working tree holds, and the conventions being enforced are
this repository's own.

All six read one corpus through the same loader, so they agree on what
a record is, which fields it has, and which of them are edges. The edge
kinds, the enums, the claim shape and the `area` vocabulary come from
[`doc/adr/schema.yml`](../../doc/adr/schema.yml) and
[`doc/areas.yml`](../../doc/areas.yml) rather than from constants in the
code.

## adr for

```sh
bin/cairn adr for frontend/lib/notes
bin/cairn adr for doc/security.md frontend/lib/sync/data/outbox.dart
bin/cairn adr for frontend/lib --json
```

One section per queried path, naming every record whose `binds` globs
could cover it:

```text
doc/security.md
  ADR-0001  system      accepted  The server never reads note content
  ADR-0005  encryption  accepted  End-to-end encryption is always on

nowhere/at/all.txt
  no record binds
```

Exit `0` either way — "no record binds this" is an answer.

**The query does not have to exist.** Asking about a file you are about
to write is the main case, and it is why this matches globs against the
query rather than expanding them over the files that are there.

**It over-returns rather than miss one.** `for frontend/lib` names every
record binding anything below `frontend/lib/`, and a `**` in the middle
of a glob is treated as covering whatever follows. A filter that returns
too much costs a read; one that returns too little is a silent wrong
answer, which is the failure this group exists to prevent
([P001](../../doc/principles/P001-tool-narrows-agent-argues.md)).

`--json` adds `matched`, the globs that brought each record in, so a
caller can see *why* a record was returned.

### How a glob is matched

`binds` globs are segment-aware, and neither `fnmatch` nor
`PurePath.match` reads them the way this repository writes them:

```text
*   any run of characters inside one segment; it never crosses a /
?   one character inside one segment
**  a whole segment, standing for any number of them, including none
```

So `frontend/lib/*/domain/*_record_handler.dart` stays three levels
deep, and `backend/src/main/kotlin/**` reaches as far down as the tree
goes. A glob is anchored at both ends: `backend/**` does not match
`other/backend/Sync.kt`.

## adr graph

```sh
bin/cairn adr graph ADR-0012
bin/cairn adr graph P001
bin/cairn adr graph adr-0012 --json
```

Every edge kind, in both directions, plus the tasks at the far end of
`derives_from`:

```text
ADR-0012  The change log records only what the server must know
decision, system, accepted, built full

refines         -
refined by      ADR-0018  Records on the wire; notes, labels and settings are all records
                ADR-0028  The outbox is gated; a held row carries a typed reason
depends_on      -
depended on by  -
supersedes      -
superseded by   -
derives_from    ADR-0001  The server never reads note content
derives         -
tasks           -
```

Every kind is printed whether or not it has anything in it, `-` where it
has not, so "nothing depends on this" is an answer you can read rather
than an absence you have to notice.

**The reverse edges are computed, never stored.** `refined_by`,
`superseded_by` and `derives` are not fields; writing them beside the
forward edge would make one of the two wrong the first time somebody
edited only one ([`00-RULES.md`](../../doc/adr/00-RULES.md)). Every
record's frontmatter carries a comment saying so and naming this
command, so an agent reading a file directly does not conclude that
nothing points at it.

**`tasks` is the other end of `derives_from`.** A principle names no
task; the task carries `derives_from: [P00N]` in its `00-meta.yml`,
which is roady's file rather than cairn's — so this section is
[`roady task deriving`](../../roady/doc/reference/task.md#task-deriving)'s answer, run as a
command. A provider that is absent costs this section and warns on
stderr; every edge above it is computed here either way. It is the only
command in this group that asks, because 111 metadata files
are not free and `for` and `check` are the two that run often.

An edge naming a record that is not there is still listed, as
`(no such record)`. `check` is what calls that a defect.

`--json` keys the reverse edges by their own names — `refined_by`,
`depended_on_by`, `superseded_by`, `derives` — so the two halves of the
payload never collide.

An id no record carries is refused with exit `1`.

## adr rests-on

```sh
bin/cairn adr rests-on ADR-0001#r1
bin/cairn adr rests-on ADR-0001#r1 --json
```

Claims are addressable, so a record can rest on one claim rather than on
a whole decision. This is the query for the day a measurement turns out
to be wrong:

```text
ADR-0001#r1  logical
  It is what keeps end-to-end encryption a client-only concern. The moment
  any server feature depends on plaintext that door closes, and it closes
  quietly, which is why it was shut at the start.

by edge         -
in prose        -
```

An `empirical` claim also prints its `evidence`, and a `preference` its
`owner` — which together are what decide whether an agent may propose a
change at all ([`schema.yml`](../../doc/adr/schema.yml), `agent_authority`).

**The two kinds of reference are kept apart.** `by edge` is a typed
`depends_on: [ADR-0001#r1]`, which a tool can traverse. `in prose` is
the same token in another record's body, with the file and line, which
is a sentence somebody wrote. Only the body is scanned: a claim token in
the frontmatter *is* the typed edge, and scanning the whole file would
put every edge in both halves.

`ADR-0001#r1` does not match `ADR-0001#r12`.

Two refusals, both exit `1` and both naming what to ask instead:

```text
$ bin/cairn adr rests-on ADR-0001
error: ADR-0001 names no claim. Ask for one of r1 r2 r3, as in ADR-0001#r1

$ bin/cairn adr rests-on ADR-0001#r9
error: ADR-0001 has no claim 'r9'; its claims are r1 r2 r3
```

Over today's corpus every claim answers empty, because no claim
reference has been written yet. That is the honest state rather than a
bug: an edge is written only where a sentence in the record supports it.

## adr check

```sh
bin/cairn adr check
bin/cairn adr check --json
```

Seven groups of rule over the whole corpus, one finding per line, each
naming the file that carries it:

```text
doc/adr/0032-a-decision.md: depends_on: 'ADR-0099' names no record
doc/adr/0033-another.md: cycle: ADR-0032 -> ADR-0033 -> ADR-0032
```

| Group       | Reports                                                  |
| ----------- | -------------------------------------------------------- |
| `file`      | frontmatter missing or unparsable, an id that disagrees with the file name, a kind that disagrees with the directory, an id two files claim |
| `fields`    | a required field missing, a field the schema does not declare, a value outside an enum, an area outside `doc/areas.yml`, `built` missing on a decision or present on a principle, `partial` with no `built_note`, a list the schema says must carry something, a date that does not parse |
| `claims`    | a duplicate or missing claim id, an id outside `r<N>`, a kind outside the three, a `preference` with no owner |
| `edges`     | a reference naming no record, a record naming itself, a claim the target has not got, a cycle — reported as the way round it |
| `supersede` | `superseded` with nothing superseding it, `accepted` with something that does, an accepted record still resting on a superseded one |
| `paths`     | a `binds` glob matching no file in the working tree, a `detail` path the working tree has not got |
| `derived`   | a record whose frontmatter lost the line saying reverse edges are computed |

Nothing found prints `no findings` and exits `0`. Anything found prints
the findings on stdout and one summary line on stderr, and exits `2` —
a finding is an answer, not a failure, and a script has to be able to
tell it from "the records could not be read". A `2` with a stderr line
beginning `error:` is uv's, from before `check` ran, and one after a
`usage:` line is a usage mistake ([Exit codes](#exit-codes)).

The `supersedes` edge is exempt from the `supersede` rule about resting
on a superseded record: pointing at the record it replaced is what that
edge is for.

### The hook

`.githooks/pre-commit` runs this, so a broken graph cannot reach a
commit unnoticed. Turning the hook on is once per
clone and is `bin/roady task check --install-hook`; both checks come
with it.

That means a record mid-edit refuses every commit, not only one that
touches `doc/adr/`. It is the same trade `task check` already makes, the
message names the file and the rule, and `--no-verify` is the escape it
has always been. The suite carries the same check as a backstop, for the
commit that used it and the clone where nobody ran the install line.

## adr list

```sh
bin/cairn adr list
bin/cairn adr list --table
bin/cairn adr list --json
```

One line per record — id, kind, area, status, built, title — so
filtering is `grep` and counting is `awk`:

```text
ADR-0001  decision   system   accepted    full     The server never reads note content
ADR-0017  decision   system   superseded  partial  Labels are entities locally; label sync is deferred
P001      principle  process  accepted    -        Tool narrows, agent argues
```

A principle carries no `built` and shows `-`, so every line has the same
six fields.

```sh
bin/cairn adr list | grep ' none '        # settled and not built
bin/cairn adr list | awk '$3 == "client"' # everything about the client
```

`--table` renders the table [`doc/adr/README.md`](../../doc/adr/README.md)
carries, **to stdout**, for the maintainer to paste. It does not write
that file: generating a documentation page would make it a build
artefact, and `Nothing writes` is the property this group is worth
having for. Decisions only — that page indexes the decisions, and the
principles keep an index of their own.

The Status column joins the two fields that used to be one: `status`,
then what `built` holds, then `built_note` as a trailing clause. A
superseded record names its successor instead, which is a reverse edge
and is computed.

`--json` prints every record's whole frontmatter, claims and edges
included. `--table` and `--json` are mutually exclusive.

## adr audit

```sh
bin/cairn adr audit
bin/cairn adr audit --json
```

Which records a semantic pass would be handed, which recorded verdicts
still describe the records they were made about, and which records
nothing has read:

```text
31 records, scope all
3 verdicts: 2 current, 1 stale; 4 records no pass has read
ledger: doc/adr/audit-ledger.yml

current
  dismissed      ADR-0004 ADR-0011
    different layers of the same stack, not a conflict

stale
  tension        ADR-0014 ADR-0017  ADR-0014 changed
    the sync window and the retry budget disagree

never read
  ADR-0031  The notes list computes its own layout
```

Exit `0` always. "Nothing has been judged" is a state to report, not a
finding — `2` stays `check`'s.

**This command does not judge.** Whether two decisions contradict each
other needs meaning, and that is
[`skills/adr-audit.md`](../../skills/adr-audit.md)'s
([P001](../../doc/principles/P001-tool-narrows-agent-argues.md)). What
is deterministic is the bookkeeping around it, and that is all of this.

### The ledger

`audit-ledger.yml`, beside the records. Its shape is written once, in
[`doc/adr/00-RULES.md`](../adr/00-RULES.md) — the format belongs beside
the record format, not in a reference page for the command that reads
it. An absent file is an empty ledger, not an error: a corpus nobody has
audited is the normal first case.

**The skill writes it; this command reads it.** That is what keeps the
group's `No command here writes` true while still giving the pass a
memory, and `test_adr.py` carries it as a backstop over every module in
the group.

### What "stale" means

A verdict carries the hash each record it names had when it was judged.
It is **current** while all of them still match and **stale** as soon as
one differs — or the record is gone, which is reported apart because it
means something different to a reader.

This holds for a dismissal as much as for a finding. A pass that ruled
two records only *look* contradictory does not have to rule it again
next time, and does have to the moment either record is edited.

A record is **never read** when no pass has read it at the content it
has now. A record edited since the pass that read it comes back.

### Why there is no candidate heuristic

The first sketch had the command narrow to *suspect pairs* — records
sharing a `binds` glob or an `area` with no edge between them — so that
only those were judged. Measured over a real 31-record corpus:

```yaml
pairs_total:            465
same_area_no_edge:      178      # 18 of 31 records are one area
binds_overlap_no_edge:   81
full_prose:        ~55k tokens   # the whole corpus is one read
```

`area` narrows nothing at that distribution, and `binds` and the edges
are routinely added *after* the records were written — so a filter over
them narrows by the least trustworthy field in the corpus, and the gaps
in it are part of what the pass is looking for.

So `scope` is `all`, and the ledger records that. The field exists so a
narrower selection has somewhere to say what it did, and because the
unit of a verdict is the set of records it names — a pair being a set of
two — a heuristic can arrive later without a migration.

## Structure

```text
bin/cairn_lib/adr/
├── model.py      Record, Claim, Alternative, Reference, Vocabulary, Corpus
├── loading.py    frontmatter -> Corpus, and the two vocabularies
├── globs.py      matches and overlaps, segment by segment
├── graph.py      forward and reverse edges, and the task edges
├── claims.py     rests-on: typed edges, and the prose scan
├── checking.py   the rules, each naming the file and what is wrong
├── listing.py    one line per record, and the index table
├── auditing.py   the ledger, and which verdicts still hold
├── errors.py     AdrError, so the top level reports it like any group
└── cli.py        add_group(), the handlers, and both renderings
```

The split is by concern rather than by command, because the queries
share a loader, a model and the glob matcher — the same shape roady's
roadmap group has.

`Record` names the fields the commands reason about and keeps the whole
frontmatter mapping beside them, so a field added to `schema.yml`
reaches `check` without this model learning about it. It also keeps the
frontmatter **text**: the derived-edges line is a comment, and a parser
drops comments.

Edges are a mapping keyed by edge kind rather than four named
attributes. The kinds are declared in `schema.yml`, and a fifth one
there is traversed without a field being added here.

A file that cannot be read as a record does not stop the load. It is
carried as an `Unreadable` beside the records, so `check` reports it and
every other command still answers the question it was asked, with a
warning on stderr. A corpus that refused to load would have nothing to
say about the one file that broke it.

`AdrError` derives from `CairnError`, so the entry point reports it as
`error: …` with exit code 1 without knowing this group exists.

## Exit codes

| Code | Meaning                                                      |
| ---- | ------------------------------------------------------------ |
| `0`  | the command succeeded                                         |
| `1`  | the records could not be read, or the reference was refused   |
| `2`  | `check` found something                                       |

The launcher's own failures are not answers: a `2` that uv returns
comes with a stderr line beginning `error:`, which cairn prints only
with `1`, and `env` exits `127` when uv is not on the PATH. Nor is a
usage mistake, which also exits `2`, after a `usage:` line
([the README](../../README.md#exit-codes)).

## Tests

```sh
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
```

`test_adr.py` writes fixtures into a temporary corpus that copies this
repository's real `schema.yml` and `doc/areas.yml`, so every rule is
checked against the vocabulary that ships and a fixture only has to
break the one rule it is about. The commands themselves are driven
through the top-level parser against this repository, which is the
corpus they are about.

It carries the backstops the hook cannot give: `check` over this
repository finds nothing, every `binds` glob in the corpus matches a
file that is there and overlaps both that file and the directory above
it, and every record still carries its derived-edges line. All of them read.
