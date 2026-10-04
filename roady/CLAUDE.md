---
applyTo: "roady/**"
---

# roady

The work records: what is planned, what is being worked on, what is
done. Read [`../CLAUDE.md`](../CLAUDE.md) as well — everything there
about interaction, code quality, testing, documentation and commits
holds here, and this file carries only what is roady's alone.

## Tests

From `roady/`, on the floor `bin/roady` declares:

```bash
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
```

Never through a bare `python3`: the machine's may be older than the
floor, and the suite fails on purpose when it is.

## What roady must never assume

- **cairn is not installed.** No module here imports `cairn_lib`, and
  no test does. A project may adopt roady alone.
- **The store is in this repository.** It is usually a sibling
  directory, and every path roady prints is relative to the repository
  it was run in, not to the store.
- **The store sits beside the worktree.** A worktree can be anywhere —
  Claude Code puts its own inside the checkout — so a relative `store`
  leaving the checkout is read from the same place in the **main**
  worktree, and every worktree names one store. One inside the checkout
  is each worktree's own copy.
- **The working directory is the only thing that says which
  repository.** Never a stored path, a flag's default or an inferred
  sibling: a project is worked by several worktrees at once, and a
  command resolving to any tree but the one it was run in would answer
  for another agent's branch with no error to notice. The main worktree
  anchors the store and never the repository. Only `task accept` and
  `task check --install-hook` refuse when the working directory is a
  store; `task check` answers there and skips the one scan that needs a
  working tree. A store nested inside its own repository resolves to
  the repository, so nothing refuses there.
- **A hook's git environment is not the store's.** git exports
  `GIT_DIR` and `GIT_INDEX_FILE` to a hook in a linked worktree, and a
  git call inheriting them is answered by that repository whatever `-C`
  names. `repository.py` drops them and `GIT_WORK_TREE` from every call
  but the one reading the tree being committed: one rule, every call
  naming its tree by `-C` alone, has no caller that can get it wrong.
  The price: a repository git finds only through those variables — a
  bare git directory with a separate work tree, the "dotfiles" layout —
  fails there. Dropping them for store calls alone would mean telling a
  store call from a worked-repository one at every caller, a flag
  through `transition.py` and `landing.py`; possible, and a change of
  its own.
- **The configuration is in one of two files.** `.cairn/roady.yml`
  naming a `store` marks a repository; the same filename naming none is
  a store's own, and carries `identity` and `overview`. Nothing is
  declared twice. A test fixture that writes `store:` and nothing else
  is a repository, which is what nearly all of them are.
- **The store carries its own format.** `schema.yml`, `00-RULES.md` and
  `instructions.md` live beside the tasks they govern, so a store can be
  read without this tool's copy of anything.

## The two questions cairn asks

`task touching <path>...` and `task deriving <ID>` are answered here and
consumed by another process. Their JSON is a contract:

```json
{"paths": [{"path": "...", "tasks": [{"id", "status", "title",
                                      "path", "matched"}]}]}
{"tasks": [{"id", "status", "title"}]}
```

Changing a key breaks `cairn context` and `cairn adr graph` silently —
cairn degrades to a warning rather than failing, which is right for a
missing neighbour and wrong for a renamed field. Both shapes are pinned
in `bin/tests/test_touching.py` and `bin/tests/test_deriving.py`.

## Writing to a store

`task new`, `task organize`, `task place`, `task ready`, `task start`,
`task review`, `task accept`, `rfc new`, `rfc state`, `rfc review` and
`rfc verdict` write. Like
every command they take `--roadmap`, which has one meaning everywhere
— the store — and replaces nothing else: the repository a command
works on, and the branch `accept` lands, stay the working directory's.
It is declared once, by the parser class in `cli.py`; a new command
gets it from there and must not declare its own.

Where the working directory is in no repository the flag is the
fallback, and there is no working directory's repository to keep. The
store's parent stands in for one only for a command declaring
`guesses_repository` — `task touching`, `task deriving` and `task
path`, the reads cairn asks. Every other command gets no root, as in a
store: a new command that writes or reads a working tree must not
declare it.

`task accept` is the one command that writes to two repositories'
histories — the store's, and the work's. It commits the store under the
identity in `roady.yml`, never under the maintainer's. Where `main`
already holds the work and `--sha` names it, it writes the store alone.

Every writer says what its store commit carried and what it left
uncommitted, read back from git after the write — `report_committed`
and `report_left` in `task/cli.py`, over `task/carried.py`. Each commits
a different subset of what it wrote, and one state left behind, a plan
waiting for the maintainer's read, is deliberate; the two lines are
what tell it from a forgotten write. A new writer reports through the
same two, `left nothing` included. `organize` is the one writer that
commits nothing: its move rides the task's next transition, which
commits the task's directory in every tier. `place` commits only the
files it changed, and no transition ever commits a milestone list.
`rfc new`, `rfc state`, `rfc review` and `rfc verdict` commit the
RFC's directory alone, and a file left in it names `rfc state <ID> <its
state>`, the move that commits edits (`rfc/writing.py`). `rfc review`
and `rfc verdict` are the writers that re-emit YAML: a verdict needs
more than one line, so they rewrite the `reviewers:` block alone and
read the file back before writing (`rfc/rows.py`). Each writes one kind
of row only — an agent's, a human's — so neither can stand in for the
other.
