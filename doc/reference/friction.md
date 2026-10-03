# cairn friction

One query over the friction inbox: what got in the way while working
here, and has not been judged yet. The store is a directory outside
every checkout, named by `friction.store` in `.cairn/cairn.yml`; the
group writes nothing in it. Installation and the shape of the tool are
in [`../../README.md`](../../README.md); the overview above this
reference is [the toolbox](../toolbox.md). The format the store holds is
[`doc/friction/00-RULES.md`](../friction/00-RULES.md).

| Command                 | Answers                                    |
| ----------------------- | ------------------------------------------ |
| `cairn friction list`   | "What has been reported and not judged?"   |
| `cairn friction store`  | "Where does a report go?"                  |

```sh
bin/cairn friction --help
```

The inbox is deliberately outside the repository. Three to five
worktrees share one project, and a store inside the tree either silos
per worktree or has to be tracked and merged. That is also why the path
is configuration rather than a convention: it is the one thing about the
inbox a checkout cannot work out for itself.

## friction list

```sh
bin/cairn friction list
bin/cairn friction list --all
bin/cairn friction list --paths
```

Every report the ledger's `judged` does not name, printed **verbatim**
and oldest first, then one summary line.

```text
task-execute-F059           2026-08-16  {cairn}/friction/reports/task-execute-F059.md

- The plan's inventory of contradicting documents came from prose, so
  the two it missed were found by grep in the last step instead.

11 pending, 6 judged
```

A report's body is text and stays text. The sections this inbox was
seeded from were written with `##` and with `#`, with `*` bullets and
with `-`, and one item as a YAML block — so nothing here parses an item,
and no rewriting happens between the file and the terminal.

Both halves of the summary count reports on disk, so they add up to what
the store holds.

| Flag      | What it changes                                          |
| --------- | -------------------------------------------------------- |
| `--all`   | the reports a pass has judged are printed too             |
| `--paths` | one path per line, no bodies and no summary               |

`--paths` is what a pass pipes: `bin/cairn friction list --paths | wc -l`
is how many are waiting.

**Nothing pending is an answer, not a failure.** The exit code is 0 for
an empty inbox, and 1 only when the store could not be read at all — no
`friction.store` declared, or a declared one that is not there. Both
messages name the path.

**A report needs no frontmatter.** A field it leaves out is read from
where the report carries it anyway: the skill and the origin from the
name, `<skill>-<origin>` — a trailing `YYYY-MM-DD` is a date origin
taken whole, and any other origin is what follows the last hyphen — and
the date from the day the file was last written, so an appended report
sorts by the part a pass has not read. A field the frontmatter does
carry wins.

Softer problems are warnings on stderr and leave stdout the answer:
frontmatter that will not parse or is not a mapping, a name with no
hyphen where the frontmatter does not give the skill and the origin, a
ledger that will not parse, and an id in `judged` that no report on disk
carries. A report is evidence somebody wrote down, and dropping it
because a field is absent loses the one thing the inbox is for.

### What it will not do

It clusters nothing, counts no recurrences and hides nothing beyond
`judged`. "The same friction phrased differently" is semantic, and per
[P001](../principles/P001-tool-narrows-agent-argues.md) that half is the
agent's — `skills/workflow-retro.md` is where it is done.

In particular the listing never reads the ledger's `items:`. A verdict
is per item and one item spans several reports, so a listing that
filtered on verdicts would hide the dismissed item that has recurred —
which is the case the whole inbox exists for.

## friction store

```sh
bin/cairn friction store
mkdir -p "$(bin/cairn friction store)/reports"
```

The directory, one line, whether or not it exists. An agent about to
write a report cannot find the store by looking around — it is outside
the checkout — and one command beats the path being named in four
documents that then drift.

Printing it does not create it. A project that declares no
`friction.store` is told so by name rather than given a default: a
directory nobody created would be indistinguishable from an empty inbox.

## Tests

```sh
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
```

`test_friction.py` builds a temporary store per test, because the store
being outside the checkout means there is no fixture project to point
at — a temporary directory *is* the shape the command reads. Two
properties are checked directly: a body comes back as it was written,
whatever markup it carries, and a ledger full of verdicts changes
nothing about what is listed.
