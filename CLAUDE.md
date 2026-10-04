---
applyTo: "**"
---

# cairn and roady

Two command line tools over the records a project keeps.

```
bin/            cairn: the decisions, the registries, the traps, and what
                governs a path
roady/bin/      roady: the work records — planned, in progress, done
```

They ship separately and neither imports the other. `roady/CLAUDE.md`
carries what is roady's alone; read it before working under `roady/`.

## The one property everything rests on

**A tool narrows; an agent argues** ([P001](doc/principles/P001-tool-narrows-agent-argues.md)).
Every command here exists because the answer is deterministic and an
agent working it out by reasoning would be slower, dearer and sometimes
wrong. A command that needs judgement is the wrong command; a rule an
agent keeps breaking becomes a guard
([P003](doc/principles/P003-repeated-violation-becomes-a-guard.md)).

## Start here

- **`bin/cairn context <path>`** — everything that governs the file you
  are about to change. Run it first; the pages below are what it names
- `README.md` — what cairn is, the configuration, the seam, the tree
- `roady/README.md` — the same for roady
- `doc/toolbox.md` — which command answers which question
- `doc/reference/` — one page per group: how each command works
- `doc/principles/` — the frames decisions fall out of; few, and binding
- `doc/design-notes/` — thinking that has not settled; each note ends in
  the principles, decisions and tasks it produced, and what stayed open
- `doc/adr/` — decisions of cairn's own. None yet; the format and the
  rules are here, and they are what `adr check` reads a project's by
- `doc/friction/` — what a friction report is, who writes one and who
  judges it. The inbox itself is outside the checkout
- `skills/` — one file per activity upstream of a task; `roady/skills/`
  has the task activities themselves, reviewing an RFC and leading a
  milestone. `bin/cairn skills list` and
  `bin/roady skills list` are what a consumer reads them by, and a
  skill is referred to by its **name**, never by a path

## Commands

```bash
# cairn's suite, then roady's, on the floor the launchers declare
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
cd roady && uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
bin/cairn adr check                                  # cairn's own records
roady/bin/roady roadmap next                         # what to work on next
```

Never through a bare `python3`: the machine's may be older than the
floor, and each suite fails on purpose when it is.

The fixture projects under `bin/tests/project/` and
`roady/bin/tests/project/` are complete repositories. Run a command
there to see what it answers; they are the only projects these tools
ship with.

## Interaction

- **The user is an experienced developer.** Skip the basics.
- **Answer in structure, not in prose.** YAML blocks, tables and short
  lists read faster than paragraphs; keep prose for what structure
  cannot carry — a trade-off, a diagnosis, a "why not".
- **Draw, and say which language you are drawing in.** A diagram is a
  wire format, not an artifact: ASCII in the terminal beats a generated
  file. Tag it with its type — CD, OD, SD, SC.
- **Present real decisions as decisions.** Where a fork has genuine
  trade-offs, give 2-4 options with honest pros and cons plus a clear
  recommendation, rather than choosing silently. Where there is an
  obvious default, take it and say so.
- **Ask when a request is ambiguous**, particularly about intended
  behaviour.
- **Explain what a new dependency buys** — and what it costs. These
  tools depend on uv and git; uv brings Python 3.11 or later and PyYAML,
  the one package the launchers declare. A package added to that list,
  or a raised floor, is a new dependency, and a decision rather than a
  convenience.

## Code quality

- **One module per concern, and say the concern in the docstring.**
  Every module here opens with what it is for and what it refuses to do;
  a module whose docstring cannot be written has not been scoped.
- **Separation of concerns.** A loader reads, a model holds, a checker
  judges, a cli prints. Nothing prints from a loader.
- **Meaningful names, no abbreviations.** One concept keeps one name.
- **Simple over clever.** Clever code bills the next reader.
- **Short, single-purpose functions**, ideally under 20 lines.
- **80-character lines.**
- **Handle errors; never fail silently.** A group raises its own error
  type under the tool's base, and the entry point is what prints it.
- **Immutable by default.** Frozen dataclasses for everything read.
- **Build for testability.** Every loader takes what it reads as an
  argument. A module that discovered its own paths could not be pointed
  at a fixture, which is how these suites work.
- **No third-party test dependency.** `unittest`, and hand-written
  fixtures.

## Testing

- **Arrange-Act-Assert.**
- **Name tests after the behaviour**, not the method: "a glob that
  matches no file in the working tree is a finding", not
  "test_check_3".
- **Test the contract, not the internals.** Drive the real entry point
  where the answer is a command's.
- **A fixture project, never this repository.** A test that reads "the
  repository it is run in" is a dependency on whatever project the tool
  grew up in.
- **Run the tests before claiming something works**, and report failures
  with their output rather than summarizing them away.

## Documentation

- **Funnel information.** Scoped files, indexed, over one large page.
- **Explain WHY, not WHAT.** The code shows what it does; a comment
  earns its place by giving the reason or the constraint.
- **Document the surprise** where the next reader will look for it: a
  heading stating the claim on the page its subject already has, a
  `trap:` block naming the code it is about, then the prose.
- **Write for the next reader, not the reviewer.** Never leave comments
  that narrate the change ("now uses X", "fixed to handle Y").
- **Keep docs true.** When behaviour changes, fix the doc describing it
  in the same pass. A confidently wrong doc is worse than none.

## Decisions (ADRs)

Settled decisions live in `doc/adr/`, one numbered file each, indexed in
`doc/adr/README.md`; the frames they fall out of are in
`doc/principles/`. cairn has no decisions of its own yet — what is here
is the format, and it is the same format `adr check` reads a project's
records by.

- **`doc/adr/00-RULES.md` governs both directories** — how a record is
  edited and what that obliges elsewhere, the four edges, the rule that
  a reverse edge is never written.
- **`doc/adr/schema.yml` is the record format**, and `doc/areas.yml` the
  `area` vocabulary both directories and the design notes share.
- **`bin/cairn adr for <path>` says which decisions bind a path.**
- **`bin/cairn adr audit` says what still has to be judged for
  meaning**, and the `adr-audit` skill is the pass that judges it.
  `check` proves the graph is well-formed and never reads what a
  record says.

## Roadmap

The board is not in this repository. A sibling directory is the store,
named by `store:` in `.cairn/roady.yml` and printed by
`roady/bin/roady roadmap store`; it is read and written by roady:

```bash
roady/bin/roady roadmap status
roady/bin/roady roadmap next
roady/bin/roady roadmap store
roady/bin/roady task path T024
```

- **A task is a directory**, `<id>-<slug>/`, in one of three tiers. The
  status lives in its `00-meta.yml` and the tier follows from it —
  `roady task organize` moves the directory in the same commit as the
  status edit. Reference a task by its id, never by its path.
- **The store carries its own rules.** `00-RULES.md` and
  `instructions.md` are in the store, beside the schema every record
  there is read against. `roady/bin/roady roadmap store` says where
  that is; do not write the path down, which is how four skills came
  to carry four stale versions of it.
- **Follow the skill that matches the activity.** `roady/bin/roady
  skills list` has one per task activity — `task-create`,
  `task-prepare`, `task-execute`, `task-review`, `task-split`,
  `task-update` — and
  `bin/cairn skills list` the sessions upstream of them, of which
  `design-sparring` is the one a task usually comes out of. A session
  that drives a milestone through agents loads `milestone-lead` at its
  start, and the agent it hands an RFC to loads `rfc-review`. Each is
  reached by name: `skills path <name>` prints its file.
- **Long-term knowledge leaves the task.** Records, documentation and
  this file hold what outlives the work.
- **A change spanning two repositories is one commit in each.** The one
  carrying most of the change takes the `Closes <ID>` footer; the others
  name the id in the body without a keyword, so a footer scan finds
  exactly one.

## Friction

Where the workflow, the tooling or the instructions got in the way.
Record it; never judge it. You are deep in one task, you cannot see
whether this recurs, and you have an interest in moving on — it is
judged later, across several tasks, by the `workflow-retro` skill.

```bash
bin/cairn friction store    # where a report goes
bin/cairn friction list     # what is waiting to be judged
```

- **One file per activity that hit it**, `<skill>-<origin>.md` under the
  store's `reports/`: the skill that was running, and the task id it was
  about — a date where there was none. A second session on the same pair
  appends to the file it finds. The store is outside every checkout, so
  ask the command where it is.
- **No report when there was no friction.** An agent required to file
  something finds something, and a manufactured item hides the recurring
  one.
- **Say in chat which it was**, at the end of every session that ran a
  skill: `friction: none`, or the path it wrote. That line is what
  prompts the next pass.
- **Observation, never a proposal.** What happened — the rule that was
  ambiguous, the check that could not fail, the file that was not where
  the instruction said — not what to do about it.
  `doc/friction/00-RULES.md` is the shape and the only place it
  is written down.

## Commits

Keep the commit message short. Do not commit, instead propose a commit message
to the user. You MUST NOT git push.

```yml
commits:
  commit: never
  push: never
  propose_commit_message: true
  format: '<type>(<scope>): <subject><\n\n<body>\n\n<footer>'
  type_format: singular
  type:
    - feat
    - fix
    - refactor
    - test
    - style
    - chore
    - doc
  scope:
    - sync
    - notes
    - editor
    - auth
    - labels
    - settings
    - frontend
    - backend
    - roadmap
    - adr
    - '...'
  subject:
    lowercase: true
    voice: >
      as the docs: say what the change does for the reader, not which class it added;
      "give the trash a screen, and a way out of it", not "add TrashScreen".
  body:
    content: reasons and what was wrong before
    rules:
      line_length_max: 76
      concise: true
  footer:
    render: recommended
    when: task_context
    format: "<keyword> <task-id>[, <keyword> <task-id>]*"
    keyword_semantics_source: task.status
    examples:
      - 'Closes F001'
      - 'Closes F001, Creates T020, Deprecates R001'
```
