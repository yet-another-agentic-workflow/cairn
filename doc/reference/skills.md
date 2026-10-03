# cairn skills

The procedures this installation ships, and where they are. A skill is
one markdown file per activity: frontmatter naming it and saying when to
reach for it, prose saying how. Installation and the shape of the tool
are in [`../../README.md`](../../README.md); the overview above this
reference is [the toolbox](../toolbox.md).

| Command                        | Answers                             |
| ------------------------------ | ----------------------------------- |
| `cairn skills list`            | "Which procedures exist here?"      |
| `cairn skills path <name>`     | "Where is that one written?"        |
| `cairn skills install <dir>`   | "Put them where my harness reads."  |

```sh
bin/cairn skills --help
```

The skills ship inside the tool rather than inside the project being
worked on, and this is the reason: a skill names commands. One that says
`cairn adr audit` is only true of an installation that has `adr audit`,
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
bin/cairn skills list
bin/cairn skills list --paths
```

One line per skill: its name, then the `description` its frontmatter
carries.

```text
adr-audit         Read the decisions a project has settled and judge ...
design-sparring   Think a design question through with the maintainer ...
workflow-retro    Judge the friction reports that have accumulated ...
```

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
bin/cairn skills path design-sparring
cat "$(bin/cairn skills path adr-audit)"
```

The file that skill is written in, absolute. Naming one that does not
ship prints what does, because a near miss is the common case, and
roady's command for the same name:

```text
error: no skill named 'task-prepare'; this one ships adr-audit,
design-sparring, workflow-retro. The work-record skills ship with roady:
roady skills path task-prepare
```

The second half is there because of how the skills are typed. The
plugin ships `skills/` and `roady/skills/` under one prefix, so a task
skill is `/cairn:task-prepare` in a session, and the name invites this
tool. The pointer is printed for every unknown name: cairn neither lists
nor checks roady's skills — whether roady has one is roady's answer, and
a copy of its list here would be the first thing to drift. The exit code
stays 1.

## skills install

```sh
bin/cairn skills install ~/.local/share/agents/skills
```

Writes one `<name>/SKILL.md` link per skill into the given directory,
creating it if it is not there. A harness that discovers procedures by
reading a directory then finds them all, under the names `list` prints.

```text
adr-audit         ~/.local/share/agents/skills/adr-audit
design-sparring   ~/.local/share/agents/skills/design-sparring
workflow-retro    ~/.local/share/agents/skills/workflow-retro
3 linked into ~/.local/share/agents/skills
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

This is the one thing in cairn that writes outside the records, and it
writes only what the caller named. It knows nothing about who reads that
directory — `~/.local/share/agents/skills` above is an example, not a
default, and there is deliberately no default at all.

**Claude Code does not need this command.** This checkout is a plugin
marketplace, and a project that enables the plugin reads `skills/` and
`roady/skills/` where they are: see
[Installation](../../README.md#installation). Linking them into
`~/.claude/skills` as well would put these procedures in front of every
project on the machine, including the ones that work another way, and
under the wrong names — the plugin reaches them as `/cairn:adr-audit`.
Per-project scope is what the plugin is for.
