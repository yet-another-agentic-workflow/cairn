# roady skills

The procedures this installation ships, and where they are. A skill
is one markdown file per activity — the task activities create, prepare,
execute, review, split and update; `rfc-review`, an agent reviewing
an RFC from its perspectives ([rfc.md](rfc.md#rfc-review)); and
`milestone-lead`, the session driving a milestone through agents
while the maintainer is away: frontmatter
naming it and saying when to reach for it, prose saying how. Installation
and the shape of the tool
are in [`../../README.md`](../../README.md); the overview above this
reference is [the toolbox](../toolbox.md).

| Command                        | Answers                             |
| ------------------------------ | ----------------------------------- |
| `roady skills list`            | "Which procedures exist here?"      |
| `roady skills path <name>`     | "Where is that one written?"        |
| `roady skills install <dir>`   | "Put them where my harness reads."  |

```sh
bin/roady skills --help
```

The skills ship inside the tool rather than inside the project being
worked on, and this is the reason: a skill names commands. One that says
`roady task organize` is only true of an installation that has `task organize`,
so versioning it with the project would let the two drift apart silently
— which is exactly what happened while they lived in a store under a
path four documents also spelled out by hand.

That is also why nothing here takes the configuration. `list` and `path`
answer from the installation, and a project refers to a skill **by
name**. A path into a sibling checkout is the form that breaks the first
time a checkout moves; a name resolves from anywhere the tool is on the
`PATH`.

## skills list

```sh
bin/roady skills list
bin/roady skills list --paths
```

One line per skill: its name, then the `description` its frontmatter
carries.

```text
milestone-lead    Drive one milestone through agents while the ...
rfc-review        Review one RFC from the perspectives its pending ...
task-create       Turn an idea, a finding, a bug report or the tail ...
task-execute      Turn a prepared task into a reviewable change ...
task-prepare      Take a roadmap task from backlog to ready ...
task-review       Judge a task another agent executed ...
task-split        Break one roadmap task into smaller tasks ...
task-update       Keep a task honest when the understanding of it ...
```

The task skills but `task-review` are names `roadmap next` reports as
the action to take, so a skill renamed here without its status entry
renamed with it leaves the board pointing at nothing. A task in `review`
reports `human-review`, the maintainer's accept, which `task-review`
comes before. `rfc-review` is never reported: the board does not read
RFCs, and only the agent a lead hands an RFC id to loads it. Nor is
`milestone-lead`: a lead loads it once, at its start, and works the
board through the other skills.

The name is the file's stem, and the frontmatter has to agree with it.
A file declaring a different `name` is refused rather than listed under
one of the two: the name is what every document and every other command
refers to, and a skill reachable under two of them is a skill somebody
will link wrongly.

| Flag      | What it changes                                       |
| --------- | ----------------------------------------------------- |
| `--paths` | one path per line and nothing else, for a shell loop  |

## skills path

```sh
bin/roady skills path task-prepare
cat "$(bin/roady skills path task-execute)"
```

The file that skill is written in, absolute. Naming one that does not
ship prints what does, because a near miss is the common case:

```text
error: no skill named 'task-prepair'; this one ships milestone-lead,
rfc-review, task-create, task-execute, task-prepare, task-review,
task-split, task-update
```

## skills install

```sh
bin/roady skills install ~/.local/share/agents/skills
```

Writes one `<name>/SKILL.md` link per skill into the given directory,
creating it if it is not there. A harness that discovers procedures by
reading a directory then finds them all, under the names `list` prints.

```text
milestone-lead    ~/.local/share/agents/skills/milestone-lead
rfc-review        ~/.local/share/agents/skills/rfc-review
task-create       ~/.local/share/agents/skills/task-create
task-execute      ~/.local/share/agents/skills/task-execute
task-prepare      ~/.local/share/agents/skills/task-prepare
task-review       ~/.local/share/agents/skills/task-review
task-split        ~/.local/share/agents/skills/task-split
task-update       ~/.local/share/agents/skills/task-update
8 linked into ~/.local/share/agents/skills
```

**A link, not a copy.** Editing a skill here changes what every
directory that linked it reads, with nothing to re-run and no version to
reconcile — which is the whole point of installing rather than copying.
Only adding or removing a skill needs this command again.

The link is relative where the two directories share an ancestor, so
moving both together survives it, and absolute where the only shared
ancestor is the root, where a chain of `..` would be longer and no more
durable.

It refuses to replace a regular file, and replaces a link without
asking: the first is something a person put there, the second is this
command's own from a previous run.

This is the only thing in this group that writes outside the records, and it
writes only what the caller named. It knows nothing about who reads that
directory — `~/.local/share/agents/skills` above is an example, not a
default, and there is deliberately no default at all.

**Claude Code does not need this command.** The cairn checkout these
skills sit in is a plugin marketplace, and a project that enables the
plugin reads `roady/skills/` where it is: see
[Installation](../../../README.md#installation). Linking them into
`~/.claude/skills` as well would put these procedures in front of every
project on the machine, including the ones that track their work another
way, and under the wrong names — the plugin reaches them as
`/cairn:task-create`. Per-project scope is what the plugin is for.
