# cairn

One entry point over the records this project keeps: the roadmap, and the
groups that follow it.

A cairn is a stack of stones earlier travellers leave so later ones find
the way. That is what these records are for, and the later traveller is
usually an agent.

It needs Python 3 and PyYAML, and nothing else:

```sh
pip install pyyaml        # or: apt install python3-yaml
```

```sh
bin/cairn --help
bin/cairn roadmap --help
bin/cairn roadmap status
```

| Group     | Reads         | Reference                          |
| --------- | ------------- | ---------------------------------- |
| `roadmap` | `doc/roadmap/`| [doc/roadmap.md](doc/roadmap.md)   |

## The command-tree convention

> Every command sits under the noun it is about.

```text
cairn roadmap  status | next | overview | friction
cairn task     new | path | place | accept | archive
cairn adr      for | graph | check | audit
cairn arch     check
cairn context  <path>
```

Only `roadmap` exists today. The rest is the planned tree and nothing
else — no stub parsers, no placeholder modules — recorded here so that
the tasks adding those commands do not each invent a shape.

The tree is what makes a command findable without reading the source: a
question about a decision starts at `cairn adr`, a question about where
work stands at `cairn roadmap`.

**About, not reads.** A command routinely reads more than its own noun's
data — `arch check` reads every import in the codebase, `task archive`
rewrites task paths across the repository, `roadmap friction` reads the
result files of a range of tasks. What places a command is its subject.

**`context` is the exception, and the only one.** It answers "what
governs this path?" by returning the slice and its rules, the binding
decisions, the traps aimed at that path, and the open tasks touching it.
Four nouns, none of them the subject — the subject is the path. Filing it
under any one group would hide it from the other three: nobody looks
under `arch` for which tasks touch a file. A cross-cutting query is a
better thing to name as an exception than to misfile.

That is the exception's boundary too. A second bare verb wants a very
good reason; the test it has to pass is `context`'s — that every group in
the tree is one of its inputs, and none of them is its subject.

## Structure

```text
bin/
├── cairn                 entry point: sys.path, then cairn_lib.cli.main
├── cairn_lib/
│   ├── cli.py            prog="cairn"; registers the groups; catches CairnError
│   ├── errors.py         CairnError, the base every group raises under
│   ├── exits.py          EXIT_OK, EXIT_ERROR
│   └── roadmap/          the roadmap group; see doc/roadmap.md
├── doc/                  one reference file per group
└── tests/                unittest, no third-party test dependency
```

`cairn_lib` rather than `cairn`, because the package cannot share a name
with the executable beside it.

Adding a **command** to a group is one `add_parser` call plus a handler
inside that group. Adding a **group** is one module exposing
`add_group(groups)`, listed in `GROUPS` in `cairn_lib/cli.py`.

The entry point knows the list of groups and nothing about any command.
It does not load anything either: a group loads what it reads, so a group
with no roadmap to read does not pay for one. What it does own is the
failure path — it catches `CairnError` and `OSError`, prints `error: …`
to stderr and exits 1, so every group reports a failure the same way.

## Exit codes

| Code | Meaning                                                    |
| ---- | ---------------------------------------------------------- |
| `0`  | the command succeeded                                       |
| `1`  | the records could not be read, or the output not written    |
| `2`  | `roadmap next` found no task it can recommend right now     |

`0` and `1` are in `exits.py` and belong to every group. A group may add
codes above them for answers of its own; `2` is the only one so far.

## Tests

```sh
python3 -m unittest discover -s bin/tests
```

`test_cairn.py` covers the tree itself — that `--help` names the groups,
that asking for no group fails cleanly, and that the roadmap the tool
defaults to is the one in this repository. That last one matters because
every other test passes `--roadmap`, so without it the default could
point at nothing and the suite would still be green.
