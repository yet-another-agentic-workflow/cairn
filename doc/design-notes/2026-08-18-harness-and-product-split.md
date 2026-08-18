# Two products in one repository

**Date** 2026-08-18 · **Area** `process`

The session started as preparation for F072 — a skill that judges recorded
friction — and stopped there twice. First because friction had no home for
half the activities that produce it, and then because deciding its home
turned out to require deciding what this repository *is*. Both answers are
below; F072 depends on the second.

---

## The measurements

Taken before arguing, over 178 commits on `main`.

```yaml
by_tree:
  product only:                27
  roadmap only:                52
  product + roadmap:           72     # work and its task records, one commit
  harness + roadmap:           21
  harness + product:            4

friction_sections_in_results:  17 of 80 archived tasks
strongest_recurrence:          "a done-gate line that cannot fail, cannot
                                run, or contradicts its own checklist"
                                — F058 F059 F061 F062 F068 F071 D011 D012
hardcoded_paths_in_cairn_lib:  43 lines, ~12 distinct constants
cairn_lib_by_half:             roadmap+task 4,484 lines · adr+arch+context+
                               guard 5,542 lines
milestone_v0:                  18 tasks, every one of them harness
```

Two of those numbers moved a decision on their own. `harness + product: 4`
says the two concerns barely touch, so separating them is a rename and not
a rewrite. `roadmap+task: 4,484 lines` says the roadmap half of the tool is
not a command group with ambitions — it is half the tool.

---

## The frames

### The harness is a product, and the product must not know it exists

The repository holds two things that are developed, versioned and reused on
different schedules: keepclone, and the machinery for working on keepclone
with agents. They were entangled because they grew together, not because
anything requires it. The intent to open-source the product without
publishing either the machinery or the roadmap is what makes the
entanglement expensive rather than untidy.

### Friction does not partition by tool

The obvious design — one friction inbox per tool, each holding complaints
about its own skills — fails on the evidence. Reading the 17 recorded
sections: one item names a roady skill *and* a cairn command, another names
a convention that lives in `CLAUDE.md`, a third is about the product's own
testing guidance. More decisively, **the agent writing the report does not
know which tool owns the fix**. Deciding that is the judgement, and P003
takes the judgement away from the reporter on purpose.

So the inbox is per project, never per tool, and the routing of the fix is
what the retro does.

### Branching is the cost, not versioning

Three recorded frictions come from the roadmap being *branched* with the
code, not from it being versioned:

```yaml
F061: ids collide across worktrees, so allocation had to read every branch
F058: a prepared task reads as unprepared in the worktree it is opened in
F060: status lives on a branch until merge, which is why accept amends
```

A store that is never branched loses all three and keeps history, blame and
diff. What the maintainer wanted was to stop *authoring* roadmap commit
messages — which is a different thing, and is answered by roady writing
them itself under its own git identity.

### Layout and history are separable

Moving directories is one commit and `git log --follow` survives it.
Rewriting history is only actually needed the day something is published or
extracted, and it is cheaper then, against a clone. The two were argued as
one decision until they were separated, at which point the expensive half
turned out to be optional and the cheap half turned out to be the one that
removes today's pain.

### Build the seam, not the adapter

Cairn must stop hardcoding where the roadmap, the registries and the
records live — that is what makes it usable on a second project at all, and
it is ~12 constants. It must **not** grow a provider interface for GitHub,
GitLab or Jira. One implementation is not enough to design an interface
against; the second one tells you what the interface is. The integration
point is declared (`roadmap: { provider: roady, store: … }`) and has exactly
one implementation today.

---

## What was settled

```yaml
structure:
  /cairn:              practices and the tool — adr, arch, context, guard,
                       friction; skills/ holds design-sparring and
                       workflow-retro; roady/ is a second CLI with its own
                       bin, skills, doc and principles
  /cairn-roadmap:      the harness's own work records, roady-shaped
  /keepclone-roadmap:  the product's work records
  /keepclone:          the product, publishable; .cairn/ holds cairn.yml
                       and roady.yml and nothing else

friction:
  owner:     cairn — the format, `cairn friction list`, `workflow-retro`
  inbox:     one per project, never split by tool
  store:     outside the checkout, path named in cairn.yml, because three
             to five worktrees share one project and an in-tree store
             either silos per worktree or has to be tracked
  reporting: the rule lives once in the worked repository's CLAUDE.md;
             skills stay ignorant of it. No report when there was no
             friction — an agent required to file something finds
             something — and every session says in chat which it was
  leaving:   50-result.md loses its Friction section. By P002's own test
             the result is handover, read once by the maintainer, while
             friction is read later by a different reader with a longer
             lifetime

records:
  a repository's own records govern that repository. Cairn reads
  keepclone's ADRs and principles when working in keepclone; the harness
  principles bind harness paths in the harness repository. No extra roots
  until the gap actually bites
  principles: P001 P003 P004 → cairn · P002 → roady · keepclone keeps the
  concept with no records yet, because a product principle is earned

git:
  roady uses git for the store it manages and writes the messages itself,
  committing under its own identity via local config
  atomicity across repositories is replaced by the footer that already
  exists: the product commit carries `Closes F072`, roady records the sha
  history is extracted per repository with `git filter-repo --path`, and
  the 19 commits whose message spans the harness/product divide are
  rewritten by hand through a sha → message map, so each repository reads
  as if it had been split from the beginning
```

---

## Rejected, and why

```yaml
friction in the task directory (60-friction.md):
  the rule needs three cases — task activities, design sessions, retro
  passes — and the retro reads three globs. "Where does this go" becomes
  a question with an if in it

collecting friction from results by commit range:
  the original acceptance criteria. Needs git archaeology, breaks under
  rebase, and reads handover documents for something that is not handover

splitting the inbox per tool (.cairn/friction, .roady/friction):
  forces the reporter to judge whose fault it is before it may judge

empty "no friction" reports for the denominator:
  an agent required to file something will find something, which is the
  incentive that grows rule books. The denominator is recoverable from
  the origins that did report

a report/ → memory/ lifecycle move:
  a verdict is per item and one item spans many reports, so moving a
  whole file is the wrong granularity. The ledger marks judged reports

an ADR for the friction decision:
  ADRs here are the product's. The harness's decisions are the harness's,
  and this note plus the tool's own rules page carry them

a roadmap adapter interface now:
  speculative generality with one implementation

a cairn-roadmap "later, if it hurts":
  reversed during the session — bigger harness work needs a plan, a gate
  and a review like anything else, and F072 is the proof

rewriting history at reorganisation time as a separate exercise:
  folded in instead. 19 messages is an afternoon, and the alternative is
  a smear that is never cleaned up afterwards
```

---

## Outcome

```yaml
Outcome:
  principles: []
  decisions:  []
  tasks:      [T022, T023, T024, F072]
  still_open:
    - "How a worked repository's CLAUDE.md obtains the harness-facing
       rules once cairn ships them: a template cairn copies, a section it
       generates, or nothing at all and each project writes its own."
    - "How a change spanning several repositories is committed, reviewed
       and accepted. F072 is the first one and will have to answer it."
    - "Whether the roadmap integration point ever gains a second
       implementation, which is the only thing that would justify an
       adapter interface."
    - "Whether keepclone earns product principles of its own, or whether
       the concept stays empty there."
```
