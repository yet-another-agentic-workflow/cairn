"""Tests for the context group: the join, the block, and the payload.

The join is exercised against a model built here rather than against a
temporary repository. Everything ``context`` reads is already loaded by
somebody else and tested beside them; what is its own is what happens
when four answers meet — a directory that reaches seven slices, a path
no slice owns, a path outside every registry, a trap whose page has to
be named. Building the model directly is the shortest way to ask those.

The command itself is driven through the top-level parser against this
repository, which is the corpus it is about, the same way ``adr`` and
``arch`` drive theirs.
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.adr.model import Corpus, Record  # noqa: E402
from cairn_lib.arch.model import (  # noqa: E402
    ApprovedException,
    Architecture,
    Dependency,
    Registry,
    Slice,
    Trap,
)
from cairn_lib.cli import main  # noqa: E402
from cairn_lib.context.answer import answer  # noqa: E402
from cairn_lib.context.rendering import lines, payload  # noqa: E402
from cairn_lib.exits import EXIT_OK  # noqa: E402
from cairn_lib.provider import Touch  # noqa: E402

ROOT = Path(".")

# The fixture project the command tests are run in; the model tests
# above build their own and need no repository at all.
PROJECT = Path(__file__).resolve().parent / "project"

# Where roady is, so that the tasks section is a real call rather than
# the degrade path (which `test_provider.py` drives). It ships beside
# cairn, which is one directory in an installation and two in this
# checkout; a copy on the path wins over both.
_HERE = Path(__file__).resolve()
ROADY = next(
    (str(candidate.parent) for candidate in
     (_HERE.parents[1] / "roady", _HERE.parents[2] / "roady/bin/roady")
     if candidate.is_file()), None)

FRONTEND = Registry(name="frontend", directory="frontend/doc/slices",
                    source_roots=("frontend/lib",),
                    test_roots=("frontend/test",))

BACKEND = Registry(name="backend", directory="backend/doc/slices",
                   source_roots=("backend/src/main",),
                   test_roots=("backend/src/test",))

NOTES = Slice(
    id="notes",
    title="Notes, and the editor",
    owns=("frontend/lib/notes/**", "frontend/test/notes/**"),
    may_depend_on=(
        Dependency(slice_id="core", via=("frontend/lib/core/**",),
                   why="The theme."),
        Dependency(slice_id="sync",
                   via=("frontend/lib/sync/domain/**",
                        "frontend/lib/sync/sync_module.dart"),
                   why="A note is a record."),
    ),
    approved_exceptions=(
        ApprovedException(imported="frontend/lib/settings/data/prefs.dart",
                          origin="frontend/lib/notes/trash_cubit.dart",
                          why="Tolerated for now."),
    ),
    doc=("frontend/doc/slices/notes/notes.md",
         "frontend/doc/architecture/editor.md"),
    registry="frontend",
    path="frontend/doc/slices/notes/meta.yml",
)

CORE = Slice(id="core", title="Shared plumbing",
             owns=("frontend/lib/core/**",),
             doc=("frontend/doc/slices/core/core.md",),
             registry="frontend",
             path="frontend/doc/slices/core/meta.yml")

SYNC = Slice(id="sync", title="Push, pull and purge",
             owns=("backend/src/main/kotlin/com/keepclone/backend/sync/**",),
             doc=("backend/doc/slices/sync/sync.md",),
             registry="backend",
             path="backend/doc/slices/sync/meta.yml")

TRAP = Trap(
    path="frontend/doc/architecture/theming.md",
    line=42,
    title="AppBar applies surfaceTint at elevation 3",
    anchor="appbar-applies-surfacetint-at-elevation-3",
    binds=("frontend/lib/core/theme/**",),
    body="A shared colour role is not a shared colour.",
    fields={"binds": ["frontend/lib/core/theme/**"]},
)


def record(record_id: str, *binds: str, title: str = "A decision",
           area: str = "client", status: str = "accepted") -> Record:
    return Record(id=record_id, kind="decision", title=title, area=area,
                  status=status, decided="2026-01-01", binds=binds,
                  path=f"doc/adr/{record_id}.md")


def architecture(*slices: Slice, traps=()) -> Architecture:
    return Architecture(root=ROOT, registries=(FRONTEND, BACKEND),
                        slices=slices or (NOTES, CORE, SYNC),
                        traps=traps)


def corpus(*records: Record) -> Corpus:
    return Corpus(root=ROOT,
                  records={entry.id: entry for entry in records})


def task(task_id: str, *matched: str, status: str = "backlog",
         title: str = "A task") -> Touch:
    """One task as the roadmap provider hands it over.

    Which tokens matched is decided in the other process; what this
    suite is about is what the join and the block do with the answer.
    """
    return Touch(id=task_id, status=status, title=title,
                 path=f"tasks/{task_id}-slug", matched=matched)


def answers(query: str, *, records=(), traps=(), tasks=(), slices=()):
    return [answer(query, corpus(*records),
                   architecture(*slices, traps=traps), {query: tasks})]


def block(query: str, **kwargs) -> str:
    return "\n".join(lines(answers(query, **kwargs)))


class TheSliceSectionTest(unittest.TestCase):

    def test_a_file_answers_with_the_one_slice_that_owns_it(self):
        found = block("frontend/lib/notes/note_service.dart")

        self.assertIn("slice      frontend/notes  Notes, and the editor",
                      found)
        self.assertNotIn("frontend/core", found)

    def test_a_directory_answers_with_every_slice_below_it(self):
        found = block("frontend/lib")

        self.assertIn("frontend/notes", found)
        self.assertIn("frontend/core", found)

    def test_a_file_that_does_not_exist_yet_is_still_placed(self):
        """The main case: the query is a file about to be written."""
        found = block("frontend/lib/notes/presentation/new_screen.dart")

        self.assertIn("frontend/notes", found)

    def test_the_other_registry_answers_the_same_way(self):
        found = block("backend/src/main/kotlin/com/keepclone/backend/"
                      "sync/SyncService.kt")

        self.assertIn("backend/sync", found)

    def test_a_path_under_a_root_that_no_slice_owns_says_so(self):
        found = block("frontend/lib/nowhere/thing.dart")

        self.assertIn("no slice of the frontend registry owns this path",
                      found)

    def test_a_path_outside_every_registry_says_that_instead(self):
        found = block("doc/security.md")

        self.assertIn("outside every registry", found)

    def test_the_ports_are_named_and_the_rest_are_counted(self):
        found = block("frontend/lib/notes/note_service.dart")

        self.assertIn("core  frontend/lib/core/**", found)
        self.assertIn("sync  frontend/lib/sync/domain/**, +1", found)

    def test_a_slice_reaching_nothing_says_nothing_rather_than_blank(self):
        found = block("frontend/lib/core/theme/colours.dart")

        self.assertIn("may reach  nothing", found)

    def test_an_approved_exception_carries_the_file_that_writes_it(self):
        found = block("frontend/lib/notes/note_service.dart")

        self.assertIn("exceptions 1  frontend/lib/settings/data/prefs.dart",
                      found)
        self.assertIn("from frontend/lib/notes/trash_cubit.dart", found)


class TheOtherSectionsTest(unittest.TestCase):

    def test_a_binding_record_is_named_with_its_area_and_status(self):
        found = block("frontend/lib/notes/note_service.dart",
                      records=(record("ADR-0009", "frontend/lib/notes/**"),
                               record("ADR-0031", "backend/**")))

        self.assertIn("ADR-0009  client  accepted  A decision", found)
        self.assertNotIn("ADR-0031", found)

    def test_no_record_binding_is_an_answer_rather_than_a_blank(self):
        self.assertIn("binds      no record binds this path",
                      block("frontend/lib/notes/a.dart"))

    def test_a_trap_prints_its_heading_and_sends_the_reader_to_it(self):
        found = block("frontend/lib/core/theme/colours.dart",
                      traps=(TRAP,))

        self.assertIn("traps      AppBar applies surfaceTint at elevation 3",
                      found)
        self.assertIn("frontend/doc/architecture/theming.md"
                      "#appbar-applies-surfacetint-at-elevation-3", found)

    def test_a_trap_about_another_path_stays_out_of_the_answer(self):
        found = block("frontend/lib/notes/a.dart", traps=(TRAP,))

        self.assertIn("traps      none bind this path", found)

    def test_a_trap_that_would_not_parse_is_left_to_arch_check(self):
        broken = Trap(path="frontend/doc/architecture/theming.md", line=9,
                      reason="will not parse: mapping values are not allowed")
        found = block("frontend/lib/core/theme/colours.dart",
                      traps=(broken,))

        self.assertIn("traps      none bind this path", found)

    def test_a_task_naming_the_path_is_reported_with_its_status(self):
        found = block("frontend/lib/notes/note_service.dart",
                      tasks=(task("F055", "frontend/lib/notes/**",
                                  title="Persist the notes order"),))

        self.assertIn("F055  backlog  Persist the notes order", found)

    def test_a_task_answered_for_another_path_stays_out_of_this_one(self):
        """The keying, which is cairn's half of the question.

        Which tasks name which path is decided by the provider, one
        list per queried path. All this side has to get right is not
        printing one path's answer under another.
        """
        answered = answer("frontend/lib/notes/note_service.dart",
                          corpus(), architecture(NOTES),
                          {"backend/src/main": (task("B018"),)})

        self.assertEqual((), answered.tasks)

    def test_read_next_names_the_slice_pages_in_the_order_written(self):
        found = block("frontend/lib/notes/note_service.dart")

        self.assertIn("read next  frontend/doc/slices/notes/notes.md",
                      found)
        self.assertIn("frontend/doc/architecture/editor.md", found)

    def test_nothing_matching_at_all_still_answers_every_section(self):
        found = block("nowhere/at/all.txt")

        for expected in ("outside every registry", "no record binds",
                         "none bind this path", "no task names this path",
                         "read next  nothing"):
            with self.subTest(section=expected):
                self.assertIn(expected, found)


class SeveralPathsTest(unittest.TestCase):

    def test_each_path_gets_its_own_section(self):
        both = answers("frontend/lib/notes/a.dart")
        both.extend(answers("backend/src/main/kotlin/com/keepclone/"
                            "backend/sync/SyncService.kt"))
        found = "\n".join(lines(both))

        self.assertIn("frontend/notes", found)
        self.assertIn("backend/sync", found)
        self.assertIn("\n\nbackend/src/main", found)


class ThePayloadTest(unittest.TestCase):

    def payload_for(self, query: str, **kwargs) -> dict:
        return payload(answers(query, **kwargs))["paths"][0]

    def test_it_mirrors_the_sections_the_block_prints(self):
        found = self.payload_for("frontend/lib/notes/note_service.dart")

        self.assertEqual(list(found), ["path", "registry", "slices",
                                       "records", "traps", "tasks",
                                       "read_next"])

    def test_a_record_says_which_glob_brought_it_in(self):
        found = self.payload_for(
            "frontend/lib/notes/a.dart",
            records=(record("ADR-0009", "frontend/lib/notes/**"),))

        self.assertEqual(found["records"][0]["matched"],
                         ["frontend/lib/notes/**"])

    def test_a_task_says_which_token_brought_it_in(self):
        found = self.payload_for(
            "frontend/lib/notes/a.dart",
            tasks=(task("F055", "frontend/lib/notes/**"),))

        self.assertEqual(found["tasks"][0]["matched"],
                         ["frontend/lib/notes/**"])

    def test_it_carries_the_ports_the_block_counted(self):
        found = self.payload_for("frontend/lib/notes/a.dart")
        edges = found["slices"][0]["may_depend_on"]

        self.assertEqual(len(edges[1]["via"]), 2)

    def test_a_path_outside_every_registry_carries_a_null_registry(self):
        self.assertIsNone(self.payload_for("doc/security.md")["registry"])


class CommandTest(unittest.TestCase):
    """The command, driven through the top-level parser.

    It reads the fixture project, which is the one it is about. It takes
    no directory — cairn reads the records of the repository it is *run
    in* — so the way to point it at the fixture is to run it there, and
    that also exercises the seam: the tasks section is a real ``roady``
    call against the fixture's own store.
    """

    def setUp(self):
        if ROADY is None:
            return
        path = os.environ.get("PATH", "")
        os.environ["PATH"] = f"{ROADY}{os.pathsep}{path}"
        self.addCleanup(os.environ.__setitem__, "PATH", path)

    def run_command(self, *argv) -> tuple[int, str]:
        out, err = StringIO(), StringIO()
        here = os.getcwd()
        os.chdir(PROJECT)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, out.getvalue()

    def test_a_path_in_the_project_finds_its_slice_and_its_records(self):
        code, output = self.run_command("context", "lib/notes/note.dart")

        self.assertEqual(code, EXIT_OK)
        self.assertIn("app/notes", output)
        self.assertIn("ADR-0001", output)
        self.assertIn("doc/slices/notes/notes.md", output)

    def test_several_paths_at_once_answer_one_section_each(self):
        code, output = self.run_command(
            "context", "lib", "doc/areas.yml", "nowhere/at/all.txt")

        self.assertEqual(code, EXIT_OK)
        for query in ("lib", "doc/areas.yml", "nowhere/at/all.txt"):
            with self.subTest(query=query):
                self.assertIn(f"\n{query}\n", f"\n{output}")

    def test_the_json_carries_what_the_block_shows(self):
        _, block_output = self.run_command("context", "lib/notes")
        _, json_output = self.run_command("context", "lib/notes",
                                          "--json")
        found = json.loads(json_output)["paths"][0]

        self.assertEqual(found["path"], "lib/notes")
        self.assertEqual(found["slices"][0]["id"], "notes")
        self.assertIn("app/notes", block_output)
        for entry in found["records"]:
            with self.subTest(record=entry["id"]):
                self.assertIn(entry["id"], block_output)

    def test_the_trap_and_the_task_are_in_the_answer_too(self):
        """The two sections nothing else in this suite can reach: a
        trap read out of a page, and a task read by another process."""
        _, output = self.run_command("context", "lib/notes/note.dart")

        self.assertIn("A note is replaced, never merged", output)
        if ROADY is None:
            self.skipTest("roady is not beside cairn")
        self.assertIn("F001", output)

    def test_a_path_no_slice_owns_is_reported_as_such(self):
        _, output = self.run_command("context", "lib/nowhere/thing.dart")

        self.assertIn("no slice of the app registry owns this path",
                      output)


if __name__ == "__main__":
    unittest.main()
