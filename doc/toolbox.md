# The toolbox — cairn

Which command answers which question about the **records a project
keeps**: its decisions, its principles, its slice registries, its traps,
what governs one path, and what got in the way of working on it. Every command cairn ships has a row here:
what it is for, who reaches for it, and one or two invocations you would
actually type.

> **This page says what exists and why you would reach for it.
> `doc/reference/*.md` says how it works.**

So no row enumerates a flag. Parameters appear only inside an example
you could paste, and a reader who needs to know what a flag does follows
that row's reference. The six reference pages are
[`doc/reference/adr.md`](reference/adr.md),
[`doc/reference/arch.md`](reference/arch.md),
[`doc/reference/context.md`](reference/context.md),
[`doc/reference/friction.md`](reference/friction.md),
[`doc/reference/guard.md`](reference/guard.md) and
[`doc/reference/skills.md`](reference/skills.md);
[`../README.md`](../README.md) covers the tool itself — what to install,
the command tree, the exit codes.

The work records — what is planned, what is being worked on, what is
done — are [roady](../roady/doc/toolbox.md)'s, and a project may adopt
either tool alone. Where the two meet, cairn runs a roady command:
`context`'s tasks section and `adr graph`'s are roady's answers.

**A command without a row here is not shipped.**
`bin/tests/test_toolbox.py` holds both halves of that: every command in
the real parser tree has a row, and every `bin/cairn` invocation on this
page names a command that exists. It checks that a row is there. It runs
nothing.

The rows marked **agent** are as much the point of this page as the rest
([P001](principles/P001-tool-narrows-agent-argues.md)): a command is
deterministic, fast and costs no tokens, and working the same answer out
by reasoning is none of the three.

cairn needs uv, which runs it on Python 3.11 or later with PyYAML, plus
git for the commands that ask what the repository holds.

| Question |
| -------- |
| [What will the harness refuse before it runs?](#what-will-the-harness-refuse-before-it-runs) |
| [What governs this path, and who else is in it?](#what-governs-this-path-and-who-else-is-in-it) |
| [What governs this file, and what does this decision rest on?](#what-governs-this-file-and-what-does-this-decision-rest-on) |
| [Which slice is this, and what may it reach?](#which-slice-is-this-and-what-may-it-reach) |
| [What got in the way, and has nobody judged it yet?](#what-got-in-the-way-and-has-nobody-judged-it-yet) |
| [Which procedure do I follow, and where is it?](#which-procedure-do-i-follow-and-where-is-it) |

---

## What will the harness refuse before it runs?

### `bin/cairn guard bash`

**Who** both, though the harness is what calls it · **Reference**
[`doc/guard.md`](reference/guard.md)

Claude Code runs this before every Bash call an agent makes. It refuses
`fvm` outside the directories the project pins its toolchain in —
`frontend/` and `mobile/` unless `toolchain.pins` in `.cairn/cairn.yml`
says otherwise, in any worktree of the repository — and `flutter` or
`dart` unpinned anywhere, judging and correcting each against the pins
of the worktree the call runs in. It also refuses `pkill -f` and
`pgrep -f` with a pattern that matches the command line of the shell
running the call — Claude Code's wrapper, with the call inside it. A
refusal carries the command to send instead wherever one can be shown
to pass — so an agent that reads it corrects itself in one turn instead
of retrying; a pattern no bracketing frees (`bash`, `.`), or one whose
match cannot be told, is refused with the reason alone. Doubt counts as
a refusal: `cd $TARGET` in front of `fvm` leaves the directory unknown.
It refuses what would run and never what is merely mentioned, so
grepping the docs for `flutter test` passes.

It is inert until the maintainer approves the project hook, per worktree;
`/hooks` lists what a session actually loaded. Run by hand it answers
what a call would do without spending a turn finding out:

```sh
echo '{"tool_name":"Bash","cwd":"'"$PWD"'","tool_input":{"command":"fvm flutter test"}}' \
  | bin/cairn guard bash
```

---

---

## What governs this path, and who else is in it?

### `bin/cairn context <path>`

**Who** both, and **agent** especially · **Reference**
[`doc/context.md`](reference/context.md)

The first command to run before changing a file. It answers four
questions at once — which slice this is and what that slice may reach,
which decisions and principles bind it, which traps are aimed at it, and
which unfinished tasks are already in it — where an agent would
otherwise open the architecture index, then a component page, then the
ADR index, then the traps, and hope the right ones were among them. The
fourth question is not answerable by reading at all: nothing but this
says who else is in the code.

The query does not have to exist, which is the main case — you are about
to create the file. Any form names it: absolute, or relative — from
where you stand, falling back to the root when only the root's reading
exists, or for a new file only its directory; when both are there as
different places, the answer is from where you stand and notes the
root's reading under the path. A path outside the
checkout, or in another worktree nested in it, is refused. Several paths are one
answer, with what they share printed once. It names what to open next
rather than inlining it, and it over-returns rather than miss one.

```sh
bin/cairn context frontend/lib/notes/presentation/notes_list.dart
cd frontend && ../bin/cairn context lib/notes lib/sync
bin/cairn context frontend/lib doc/security.md --json
```

---

---

## What governs this file, and what does this decision rest on?

Thirty-five records, seven areas, 82 `binds` globs. Narrowing them to
the four that bind a path is a set operation over typed fields; deciding
whether those four allow what you are about to write is not
([P001](principles/P001-tool-narrows-agent-argues.md)). These commands
do the first half. None of them writes a record.

### `bin/cairn adr for <path>`

**Who** both, and **agent** especially · **Reference**
[`doc/adr.md`](reference/adr.md#adr-for)

Which decisions and principles bind a file or a directory. The failure
this prevents is not a slow search: an agent does not grep for something
whose existence it does not suspect, and then writes code that quietly
contradicts a settled decision. The query does not have to exist yet,
which is the main case — you are about to create the file. It
over-returns rather than miss one.

```sh
bin/cairn adr for frontend/lib/notes
bin/cairn adr for backend/src/main/kotlin/com/keepclone/backend/sync
```

### `bin/cairn adr graph <id>`

**Who** both, and **agent** especially · **Reference**
[`doc/adr.md`](reference/adr.md#adr-graph)

What a record refines, depends on, supersedes and derives from — and
what does each of those to it. Reverse edges are never written down, so
this is the only thing that can answer the second half: reading the file
tells you what it points at and nothing about what leans on it. For a
principle it also names the roadmap tasks carrying `derives_from`.

```sh
bin/cairn adr graph ADR-0012
bin/cairn adr graph P001
```

### `bin/cairn adr rests-on <id>#<claim>`

**Who** both · **Reference**
[`doc/adr.md`](reference/adr.md#adr-rests-on)

What is built on one claim, so that invalidating a measurement finds
everything that has to be re-read. Typed edges and prose mentions come
back separately, because one is a relationship a tool can traverse and
the other is a sentence somebody wrote.

```sh
bin/cairn adr rests-on ADR-0001#r1
```

### `bin/cairn adr check`

**Who** both · **Reference**
[`doc/adr.md`](reference/adr.md#adr-check)

Dangling references, cycles, a superseded record something still rests
on, a missing field, an unknown claim kind, a `binds` glob matching
nothing. The pre-commit hook runs it after `task check`, so running it
yourself only moves a refusal earlier, where it is cheap. It reads its
vocabulary from `doc/adr/schema.yml` and `doc/areas.yml`, so the schema
stays the one place a field is declared.

```sh
bin/cairn adr check
```

### `bin/cairn adr list`

**Who** both · **Reference**
[`doc/adr.md`](reference/adr.md#adr-list)

Every record as one line, and with `--table` the index table
`doc/adr/README.md` carries — printed to stdout for the maintainer to
paste, never written. Adding a decision otherwise means editing the
record and then editing the index to say the same thing again, which is
the pair that drifts.

```sh
bin/cairn adr list | grep ' none '   # settled, and nothing implements it
bin/cairn adr list --table
```

### `bin/cairn adr audit`

**Who** both · **Reference**
[`doc/adr.md`](reference/adr.md#adr-audit)

Whether the decisions still *agree* with each other, which `check`
cannot answer: it proves the graph is well-formed and never reads what a
record says. This command does the deterministic half — which records a
pass would be handed, which recorded verdicts still describe the records
they were made about, and which records nothing has read. The judging is
[`skills/adr-audit.md`](../skills/adr-audit.md)'s.

```sh
bin/cairn adr audit
```

---

---

## Which slice is this, and what may it reach?

The boundaries the code is built on are data rather than prose:
one registry per component, one directory per slice, against the
schema they share in
[`doc/architecture/slices/`](architecture/slices/schema.yml).

### `bin/cairn arch check`

**Who** both · **Reference**
[`doc/arch.md`](reference/arch.md#arch-check)

Whether the registries still describe the code: a field the schema does
not allow, two slices claiming one path, a path under `frontend/lib`,
`frontend/test` or `backend/src` that no slice owns, a port that names
nothing, an exception with no reason — and an import under `frontend/lib`
or `backend/src/main`, or a Cargo dependency in a `Cargo.toml` under a
source root, crossing a boundary `may_depend_on` does not permit.
The pre-commit hook runs it after `adr check`, so running it yourself only
moves a refusal earlier, where it is cheap. Over-permission — a port
nothing goes through any more — prints as a notice and leaves the exit
code alone.

```sh
bin/cairn arch check
```

---

### `bin/cairn arch usage`

**Who** both · **Reference**
[`doc/arch.md`](reference/arch.md#arch-usage)

How heavily each permitted port is actually used: per edge and per `via`,
how many imports go through it and which files write them. That is what
says whether forbidding a port would cost one line or thirty, which is
the question to answer before proposing a boundary — and no rule reports
it, because a count is not a finding.

```sh
bin/cairn arch usage
bin/cairn arch usage --json
```

---

---

## What got in the way, and has nobody judged it yet?

Friction is recorded by whoever hit it and judged later, across several
tasks, by somebody with no stake in any of them
([P003](principles/P003-repeated-violation-becomes-a-guard.md)). The
inbox both commands read is a directory outside every checkout, named by
`friction.store` in `.cairn/cairn.yml`, and its format is
[`doc/friction/00-RULES.md`](friction/00-RULES.md). Neither command
writes: a report is written by the agent that hit the friction and the
ledger by the pass that judged it.

### `bin/cairn friction list`

**Who** both, and **agent** especially · **Reference**
[`doc/friction.md`](reference/friction.md#friction-list)

The reports the ledger has not judged, verbatim and oldest first, and
how many are waiting. It is what `skills/workflow-retro.md` starts from.
It clusters nothing and hides nothing beyond what has been judged —
recognising that two reports say the same thing is semantic, and per
[P001](principles/P001-tool-narrows-agent-argues.md) that half is the
agent's. Nothing pending is an answer: the exit code stays 0.

```sh
bin/cairn friction list
bin/cairn friction list --paths | wc -l   # how many are waiting
```

### `bin/cairn friction store`

**Who** both, and **agent** especially · **Reference**
[`doc/friction.md`](reference/friction.md#friction-store)

Where a report goes. The store is outside the checkout, so an agent
about to write one cannot find it by looking around, and naming the path
in every skill that might need it is four copies that drift. Printing it
does not create it.

```sh
bin/cairn friction store
```

---

---

## Which procedure do I follow, and where is it?

### `bin/cairn skills list`

**Who** both, and **agent** especially · **Reference**
[`doc/skills.md`](reference/skills.md#skills-list)

Which procedures this installation ships, and the one line each carries
about when to reach for it. A skill ships with the tool rather than with
the project because it names commands, and a skill naming a command the
installed version does not have is the drift shipping them together
prevents. The name it prints is how every document and every other
command refers to it — never a path.

```sh
bin/cairn skills list
bin/cairn skills list --paths
```

### `bin/cairn skills path <name>`

**Who** agent · **Reference**
[`doc/skills.md`](reference/skills.md#skills-path)

The file one skill is written in. The skills are inside the
installation, not inside the project being worked on, so a project that
has `cairn` on its `PATH` can read one without knowing where the tool
was installed — which is the form that survives a checkout moving. The
work-record skills — `task-prepare` and its siblings — are roady's:
`roady skills path <name>`, which an unknown name's error names.

```sh
bin/cairn skills path design-sparring
cat "$(bin/cairn skills path adr-audit)"
```

### `bin/cairn skills install <directory>`

**Who** maintainer · **Reference**
[`doc/skills.md`](reference/skills.md#skills-install)

Writes one `<name>/SKILL.md` link per skill into a directory the caller
names, for a harness that discovers procedures by reading one. A link,
not a copy: editing a skill here changes what every project that linked
it reads, with nothing to re-run, and only adding or removing a skill
needs this command again. It knows nothing about who reads the
directory. Claude Code does not need it: it reads the skills from this
checkout as a plugin — see [Installation](../README.md#installation).

```sh
bin/cairn skills install ~/.local/share/agents/skills
```

---
