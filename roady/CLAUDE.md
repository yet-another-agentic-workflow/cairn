---
applyTo: "roady/**"
---

# roady

The work records: what is planned, what is being worked on, what is
done. Read [`../CLAUDE.md`](../CLAUDE.md) as well — everything there
about interaction, code quality, testing, documentation and commits
holds here, and this file carries only what is roady's alone.

## What roady must never assume

- **cairn is not installed.** No module here imports `cairn_lib`, and
  no test does. A project may adopt roady alone.
- **The store is in this repository.** It is usually a sibling
  directory, and every path roady prints is relative to the repository
  it was run in, not to the store.
- **The working directory is the only thing that says which
  repository.** Never a stored path, a flag's default or an inferred
  sibling: a project is worked by several worktrees at once, and a
  command resolving to any tree but the one it was run in would answer
  for another agent's branch with no error to notice. Only `task check`
  and `task accept` read a working tree at all, and they are the only
  two that refuse when the working directory is a store — where every
  other command answers, because the board was never about a checkout.
  A store nested inside its own repository resolves to the repository,
  so nothing refuses there.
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

`task new`, `task organize`, `task place` and `task accept` write. They
take no `--roadmap`: they write the store of the repository they are run
in, and a flag pointing them elsewhere would make a rule enforced here
enforceable somewhere else by accident.

`task accept` is the one command that writes to two repositories'
histories — the store's, and the work's. It commits the store under the
identity in `roady.yml`, never under the maintainer's.
