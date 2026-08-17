# Making this repository work with agents

Date: 2026-08-17
Area: process

A long session reviewing `doc/roadmap/skills/` and, from there, the whole
question of how decisions, architecture and work are recorded so that
agents can act on them without rediscovering everything each time.

This note records the frames, what was settled, and what was rejected. It
is not a transcript.

---

## What started it

Three agents work in parallel worktrees, each on one task, dispatched by
hand. The work is good and the agents are slow. The maintainer wanted to
know what in the skills hurts efficiency or correctness, what to remove,
and what is missing.

---

## What the measurements said

The diagnosis changed once the corpus was measured rather than sampled.

| | |
| --- | --- |
| `10-description.md` conformance | 111/111 carry all five sections |
| `50-result.md` conformance | 63/63 carry Commit/Summary/Changes/Tests/Follow-up |
| `30-plan.md` conformance | Analysis 72/72, Risks 67, Checklist 66 |
| `20-prompt.md` | **48 of 67 had no section headings at all** |
| `ICE = impact × confidence × ease` | 0 errors in 111 tasks |

**Where structure is declared, the agents hold it to ~100%.** `schema.yml`
works. The only artifact with variance was the only one for which nothing
was declared — and it was the one the maintainer never read.

The second measurement corrected a wrong assumption about speed. Reading
`instructions.md` + `schema.yml` is ~26 KB of input, a few seconds.
Writing plan + log + result is ~18 KB of output, minutes. Thinking at
`xhigh` dominates both.

> Thinking >> Output >> Input.

So the levers are effort level and document volume. The reading ritual is
noise, and `schema.yml` was not rewritten for speed.

---

## The frames

Four models did most of the work in this session. Each is recorded as a
principle in `doc/principles/`.

* **[P001] Tool narrows, agent argues.** Anything deterministic belongs in
  a command; the model is for the judgement that remains. Filtering 32 ADRs
  to 5 candidates is code. Deciding whether the sixth contradicts them is
  not.
* **[P002] Four kinds of content, four homes.** Definition, workflow state,
  execution memory and handover have different owners and different
  lifetimes. Almost every pain in the system was one of them living in the
  wrong place.
* **[P003] A repeatedly violated instruction becomes a guard.** `CLAUDE.md`
  was sharpened twice about running `fvm` outside `frontend/`, and agents
  still fell in. That is evidence it is not an instruction problem.
* **[P004] Structure is the problem, not storage.** Consistency checking
  over decisions fails for want of written semantics, not for want of a
  database.

---

## What was settled

### The roadmap workflow

* **`20-prompt.md` is abolished.** Its unique content — the boundaries a
  preparation session settles, and a done gate written as commands — became
  two sections of `30-plan.md`. Executing a task no longer reads
  `schema.yml` or `instructions.md`; the contract is in the skill.
* **The done gate is scoped**, not maximal. A frontend card refactor does
  not run the backend suite. A gate that always checks everything gets
  worked around the moment it hurts.
* **Long checks run in the background** while the result is written. They
  are independent, and running them in sequence wastes the slower one.
* **The log stops being a diary.** Timestamp/actor/next-step is gone. A
  fact about how the system behaves goes to the documentation of its
  subject; a decision that outlives the task becomes an ADR; what remains
  is what a reader could not reconstruct from the diff.
* **`50-result.md` describes the final state**, updated in place, never an
  amendment history. It gained a **Friction** section: observation only,
  evaluated later by `workflow-retro`.
* **`task-dependency-analysis` was deleted** — never used, and
  `roadmap status -d --sort dependencies` answers the deterministic half.
* **No `task-review` skill.** Reviewing is 25 years of pattern recognition
  the maintainer cannot articulate; a skill imitating it would produce
  review theatre. `roadmap.py` now reports `human-review` and says why.

### Parallel work

* **Task ids must be allocated across every branch and worktree.** `B016`
  was claimed twice; the loader keeps only the first and warns on stderr,
  so the collision was invisible until it cost a cross-worktree rebase.
* **Claims are displayed, not locked.** Worktrees share one `.git`, branch
  names carry the task id, so `status` can show who holds what without any
  new state. A lock is state that eventually goes stale and blocks.
* **Status stays in `00-meta.yml`.** An earlier proposal to derive `done`
  from the `Closes <ID>` commit footer was rejected: one source of truth,
  and git log is an event store while status is state — rebases rewrite
  events. The footer becomes a cross-check, not a source.
* **`cairn accept <ID>` amends the status change onto the task's tip
  commit**, which has not reached `main` yet. That is what removes the
  status-only commit and the forgotten flip, without a second store.

### The task directory

Tiered, because 111 directories are noise for a human and context for an
agent:

```
tasks/<id>-<slug>/     working set: ready, in-progress, review, blocked
tasks/backlog/         milestone assignment changes, so it is not in the path
tasks/archive/         flat; the milestone is frozen but the folder is collapsed
```

`files.exclude` in VS Code was proposed and rejected: it hides from
Explorer, Quick Open *and* search, which is invisibility where the ask was
tidiness, and it helps only the human — an agent still globs 111 entries.

Referential integrity holds by construction: references between tasks name
the **id**, never the path, and the archive command rewrites the paths it
moved and then verifies that every `doc/roadmap/tasks/…` path in the repo
resolves. Measured beforehand: 2 path references from code, 34 between
tasks, and 40 files referencing tasks by bare id — the last are move-proof.

Move and status change happen in **one commit**. A tree at any hash is
internally consistent.

### Decisions

* ADRs get **YAML frontmatter** and a directory each, so evidence can live
  beside the decision. `rationale` is a list, not a single basis — a
  decision usually rests on several claims, each `logical`, `empirical` or
  `preference`.
* **Agent authority is derived, not declared**: any `preference` claim
  means escalate; otherwise any `empirical` claim means re-measure first;
  otherwise the agent may re-derive and propose. This is what tells an
  agent whether a decision is its to change.
* **Claims are addressable, not files.** Local ids (`r1`, `r2`) allow
  `ADR-0001#r1` references and an impact query. Decomposing every claim
  into its own file was rejected: claims that look alike need not mean
  alike, and the agent needs the whole decision context anyway.
* **No graph database, no solver, no vectors.** At 32 decisions retrieval
  is not the problem. A solver would need the decisions as propositions
  over a shared vocabulary, and writing that vocabulary is harder than the
  decisions themselves — which is where the industry fails at this. Once
  the semantics are typed YAML, a query over 32 files is instant, and a
  move to a store later is mechanical.
* `area:` becomes a **defined, extensible vocabulary**. It also carries the
  open-source projection: `process` versus `system` is a filter, so that
  decision costs nothing to defer.

### Architecture

* A **slice registry** — `owns`, `may_depend_on`, `patterns`, `doc` — with
  one folder per slice. `kind:` was dropped; its only consumer would have
  been `arch check`, which cares about `may_depend_on`.
* **One query keyed by path**: `cairn context <path>` returns the slice and
  its rules, the binding ADRs, the traps that point at that path, and the
  open tasks touching it. It replaces four separate reads.
* **`cairn arch check`** compares real imports against `may_depend_on`,
  turning architectural drift from a review opinion into a failing check.
* **Nothing is persisted between slice level and code.** Any third artefact
  there drifts, because nothing enforces it. The two enforceable things are
  slice boundaries and the compiler.
* **`things that bit us` is re-filed beside its subject**, with `binds:`.
  The global files keep only cross-cutting traps. The filter for an entry:
  *would someone who does not know this write wrong code?*

### Diagrams

Ephemeral. A diagram is a wire format, not an artefact: ASCII in the
terminal, tagged with its type, refined by follow-up question. Mermaid only
when a shareable artefact is wanted.

The type tag is not optional, because the type says what the picture
claims. A class diagram, an object diagram, a sequence diagram and a state
chart answer different questions — the structure, one concrete case, an
interaction over time, the behaviour inside one component — and the same
boxes mean different things in each. The question picks the type, not
habit.

Stability comes from the structured substrate, not from stored pictures: a
slice-level diagram generated from the registry is identical every time; a
class-level one needs a code extractor. `dart_cd` — the maintainer's
existing analyser, which produces a schema'd `CodeModel` JSON — is parked
until repeatedly asking for the same class-level diagram proves the need.

**UML/P is the better language and has no toolchain.** What it gets right
is that its notation is semantically defined rather than suggestive:
cardinalities mean one thing, the diagram kinds are specified rather than
conventional, and there are operations over models — a diff on class
diagrams, constraints in OCL — that treat a model as something you can
compute with instead of only look at. Its graphical form is good. The cost
is that producing it has always been manual: at the RWTH it was drawn by
hand in PowerPoint, which is unbounded work for one picture.

So the trade taken here is deliberate and lossy. The discipline that
survives without a toolchain is naming the diagram type, and being precise
about what a line means where it matters. What is given up is the
computable half — model diff, constraint checking — which stays available
as a direction if the structured substrate ever grows into it, since
`F068`'s registry and `dart_cd`'s `CodeModel` are both already models
rather than pictures.

### The meta level

Three levels, because they have different shapes:

```
doc/design-notes/   flow      unbounded, generative, dated  (this file)
doc/principles/     principle few, settled, binding
doc/adr/            decision  many, settled, binding, concrete
```

Principles share the ADR frontmatter and are queried by the same tool, with
`derives_from:` spanning both — but they keep their own directory and
index, because the ADR index answers "what binds you", and a frame is a
different question.

A design note must end with an **Outcome** block. Without it, it is a
transcript, and a transcript is not an artefact. The rules for this
directory are in [`00-RULES.md`](00-RULES.md).

---

## Rejected, with the reason

| Rejected | Because |
| --- | --- |
| Derive `done` from commit footers | Two sources of truth; git log is events, status is state |
| Status in a machine-local store outside git | No backup, and a second place to disagree |
| `files.exclude` for finished tasks | Invisibility where tidiness was asked for; helps only the human |
| `tasks/<status>/<id>/` | Status as location — a move per transition, and `schema.yml` forbids it |
| Milestone in the archive path | Edge case for unplaced tasks; `status \| grep '^v1'` answers it better |
| One file per rationale claim | ~100 files; claims are not context-free; the agent needs the whole decision |
| Graph DB / vectors / logic solver | A semantics problem wearing a storage costume |
| Reviving `dart_cd` now | Solves persistence of diagrams, which is a need that was just retired |
| A `task-review` skill | Would imitate judgement it cannot hold |
| Splitting product and architecture sparring | Entangled; classifying up front is the friction to avoid |
| A resident retro agent | A sixth terminal to watch; it is a skill run in `main` when wanted |
| Reconstructing design notes from past sessions | The outcomes are already recorded; what is missing is unspecifiable, so mining for it has no stopping condition |
| Backfilling `derives_from` across the 32 ADRs | A derivation invented afterwards is not auditable, which is the whole value of the field |

## The transcripts

128 sessions since 2026-07-30 are retained under
`~/.claude/projects/*keepclone*/*.jsonl`, ~228 MB. They are not mined
retrospectively, but they are searchable when a specific question arises:
grep locates the session, and only that one gets read. Recorded here so the
option is known to exist rather than rediscovered.

---

## Outcome

```yaml
principles: [P001, P002, P003, P004]
decisions:  []            # the ADR schema itself is task F065, not yet a decision record
tasks:      [F058, T021, F059, F060, F061, F062, F063, F064, D011,
             F065, F066, F067, F068, F069, F070, D012, F071, F072]
epic:       E17
done_in_session:
  - "batch 1: skills, instructions.md, schema.yml, model.py, CLAUDE.md — net -706 lines"
  - "the two open prompts folded into their plans; 20-prompt.md abolished"
still_open:
  - "whether the slice registry needs anything below slice level, or whether
     the code plus a generated diagram is enough"
  - "whether any existing ADR is really a principle — ADR-0001 is the candidate.
     Decided in F065, not by a sweep"
  - "when to run the open-source projection, and whether `area:` alone carries it"
  - "whether `cairn adr audit` converges cheaply enough to run often, or stays
     an occasional deep pass"
  - "whether design-sparring's two lenses stay one skill once its outputs are seen"
```
