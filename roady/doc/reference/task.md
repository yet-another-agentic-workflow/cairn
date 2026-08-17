# cairn task

Where one task sits, and the rule that says a task is named by its id.
Neither command writes anything: `path` reads the roadmap, `check` reads
the files git tracks. Installation and the shape of the tool are in
[`../README.md`](../README.md).

| Command                | Answers                                       |
| ---------------------- | --------------------------------------------- |
| `cairn task path <ID>` | "Where is that task's directory?"             |
| `cairn task check`     | "Does anything still name a task by its path?" |

## The rule both serve

> Reference a task by its id, never by its path.

A task moves between tiers twice in its life — into the working set when
it is prepared, into the archive when it is accepted — and its id never
changes. A path reference is stale the moment the task moves, and it was
never navigation to begin with: the ones this repository had were
repository-absolute and clickable in no editor.

The rule itself, and why it costs nothing, is in
[`doc/roadmap/00-RULES.md`](../../doc/roadmap/00-RULES.md).

## task path

```sh
$ bin/cairn task path F048
doc/roadmap/tasks/<id>-<slug>
```

The real answer spells out the tier and the slug; this page prints the
shape, because `check` below would find a real one here — and this file
is not the exempt one.

The directory relative to the repository root, one line, and nothing
else on stdout, so it composes:

```sh
cat "$(bin/cairn task path F048)"/10-description.md
```

The id is matched in upper case, so `f048` resolves. An unknown id is an
error rather than an empty line:

```sh
$ bin/cairn task path F999 ; echo $?
error: no task with id 'F999' in doc/roadmap
1
```

`--roadmap` points at another roadmap directory, as on every `roadmap`
command. A roadmap outside this repository answers with an absolute
path, because a shortened one would resolve somewhere else.

The lookup goes through the roadmap loader, which finds a task by its
`00-meta.yml` wherever it sits. So the answer follows the task through
the tier it is moved into, and nothing here assumes today's layout.

## task check

```sh
$ bin/cairn task check ; echo $?
no path references
0
```

With a finding, one line each on stdout and what to do about it on
stderr:

```text
frontend/lib/notes/presentation/note_editor/note_editor_screen.dart:552: F048 named by path
1 path reference. Name the task by its id; 'bin/cairn task path <ID>'
resolves one. See doc/roadmap/00-RULES.md.
```

Exit codes: `0` nothing found, `2` findings, `1` the scan could not run.
`2` rather than `1` because a finding is an answer — the same reason
`roadmap next` returns it when it has nothing to recommend.

### What counts as a finding

The task directory followed by an id: a kind letter and a number. Three
shapes that exist in this repository are deliberately not findings:

| Shape                              | Why not                        |
| ---------------------------------- | ------------------------------ |
| the task directory named on its own | it is the directory, not a task |
| `<id>-<slug>/`, `<task>/00-meta.yml` | a placeholder, in the skills   |
| a real path inside a task's own files | history; `F059` rewrites what its move invalidates |

Requiring an id after the prefix excludes the first two without an
exception list. The third is the whole task directory being skipped.

The id pattern is broader than the kinds `schema.yml` defines today, so
a sixth kind needs no change here. A false positive would be a path
under the task directory naming something that is not a task, which
cannot exist.

### The one exemption

`doc/roadmap/00-RULES.md` is exempt, by name, in `paths.py`. It carries
the rule, and a rule has to be able to show what it forbids.

The list stays at one entry. A document that needs to show the wrong
shape writes the placeholder form instead — which is what this page and
`../README.md` do, and why neither trips the check.

### What it reads

`git ls-files`, so the scan sees what the repository holds rather than
what the working tree happens to contain — `frontend/build/` holds
copies of the very comments being scanned. A staged file is in that
list, which is what makes the hook catch a new file on its first commit.

A file that does not decode as UTF-8 is skipped, and so is one git lists
that the working tree no longer holds. Neither can carry a finding.

`check` takes no `--roadmap`: it enforces this repository's convention,
and the prefix another roadmap would vary is the thing being enforced.

## The hook

```sh
bin/cairn task check --install-hook
```

Sets `core.hooksPath` to `.githooks/`, where the tracked `pre-commit`
runs the check. It is idempotent, and refuses when the setting already
points somewhere else rather than overwriting another guard. The setting
is local to the repository: a hooks path set globally is left alone, and
overridden here.

Turning it on is per clone because that setting is git config rather
than repository content. The hook script is tracked so that it is
reviewed and versioned like any other file.

`bin/tests/test_task.py` runs the scan over this repository as a test,
for the routes the hook misses: `--no-verify`, and a clone where nobody
ran the install line.

## Structure

```text
bin/cairn_lib/task/
├── errors.py   TaskError, which two modules here raise
├── paths.py    task_directory(), path_references(), and the exemption
├── hook.py     install_hook(), and the git config it reads
└── cli.py      add_group(), the handlers, and this group's exit code
```

`path_references` is a pure function over a root, a list of files and
the prefix, so the matching rules are tested against a fixture tree with
no git and no repository involved. Only `cli.py` knows that the file
list comes from git and that the prefix comes from the roadmap's
default root.

`TaskError` gets a module of its own rather than living in the module
that raises it, as `RoadmapError` does: two modules raise this one, and
neither is the other's owner.

## Tests

```sh
python3 -m unittest discover -s bin/tests
```

`test_task.py` drives `path` against a roadmap in a temporary
directory, the scan against a fixture tree, and `install_hook` against a
temporary `git init` repository — never against this one, whose
`.git/config` the maintainer's worktrees share.
