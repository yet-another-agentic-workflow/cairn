"""Tests for the context group: the join, the block, and the payload.

The join is exercised against a model built here rather than against a
temporary repository. Everything ``context`` reads is already loaded by
somebody else and tested beside them; what is its own is what happens
when four answers meet — a directory that reaches seven slices, a path
no slice owns, a path outside every registry, a trap whose page has to
be named. Building the model directly is the shortest way to ask those.

The command itself is driven through the top-level parser in the
fixture project, the same way ``adr`` and ``arch`` drive theirs — from
its root, from a directory below it, and through a symlink, because the
form a path is typed in is the caller's and the answer must not be. A
copy of it made a repository, with a worktree nested inside, is where a
path in another checkout is asked about.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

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
from cairn_lib.context.query import Placed, place  # noqa: E402
from cairn_lib.context.rendering import lines, payload  # noqa: E402
from cairn_lib.exits import EXIT_ERROR, EXIT_OK  # noqa: E402
from cairn_lib.provider import Touch, touching  # noqa: E402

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


# What the block printed for one path before several paths became one
# block, for the model OnePathIsUnchangedTest builds: two slices, record
# and task columns of unequal widths, a wrapped title, a trap page.
ONE_PATH_BEFORE = """\
frontend/lib

slice      frontend/notes  Notes, and the editor
may reach  core  frontend/lib/core/**
           sync  frontend/lib/sync/domain/**, +1
exceptions 1  frontend/lib/settings/data/prefs.dart
              from frontend/lib/notes/trash_cubit.dart
slice      frontend/core  Shared plumbing
may reach  nothing
exceptions none
binds      ADR-0009  client   accepted  Every feature is a module that wires
                                        itself and nothing reaches past the
                                        module
           P001      process  accepted  A tool narrows
traps      AppBar applies surfaceTint at elevation 3
tasks      F055  backlog      Persist the order
           B018  in-progress  Fix it
read next  frontend/doc/slices/notes/notes.md
           frontend/doc/architecture/editor.md
           frontend/doc/slices/core/core.md
           frontend/doc/architecture/theming.md\
#appbar-applies-surfacetint-at-elevation-3"""


def joined(*queries: str, records=(), traps=(), tasks=(),
           slices=()) -> str:
    """One block over several paths, each answered from one model."""
    found = [answer(query, corpus(*records),
                    architecture(*slices, traps=traps), {query: tasks})
             for query in queries]
    return "\n".join(lines(found))


class OnePathIsUnchangedTest(unittest.TestCase):

    def test_one_path_prints_what_it_printed_before_paths_were_merged(self):
        found = block(
            "frontend/lib",
            records=(record("ADR-0009", "frontend/lib/notes/**",
                            title="Every feature is a module that wires "
                                  "itself and nothing reaches past the "
                                  "module"),
                     record("P001", "**", area="process",
                            title="A tool narrows")),
            traps=(TRAP,),
            tasks=(task("F055", "frontend/lib/**",
                        title="Persist the order"),
                   task("B018", "frontend/lib/**", status="in-progress",
                        title="Fix it")))

        self.assertEqual(ONE_PATH_BEFORE, found)


class SeveralPathsTest(unittest.TestCase):
    """Several paths are one block, and what they share prints once."""

    NOTE = "frontend/lib/notes/note_service.dart"
    OTHER = "frontend/lib/notes/trash_cubit.dart"
    THEME = "frontend/lib/core/theme/colours.dart"

    def test_the_header_numbers_every_path_asked(self):
        found = joined(self.NOTE, self.OTHER)

        self.assertTrue(found.startswith(
            f"1  {self.NOTE}\n2  {self.OTHER}\n\n"))

    def test_a_shared_slice_record_and_page_print_once(self):
        found = joined(self.NOTE, self.OTHER,
                       records=(record("ADR-0009",
                                       "frontend/lib/notes/**"),))

        for once in ("slice      frontend/notes", "may reach  core",
                     "ADR-0009", "frontend/doc/slices/notes/notes.md"):
            with self.subTest(item=once):
                self.assertEqual(1, found.count(once))

    def test_an_item_every_path_shares_names_none_of_them(self):
        found = joined(self.NOTE, self.OTHER,
                       records=(record("ADR-0009",
                                       "frontend/lib/notes/**"),))

        self.assertNotIn("for ", found)

    def test_an_item_only_some_paths_have_names_them_by_number(self):
        found = joined(self.NOTE, self.THEME, traps=(TRAP,))

        self.assertIn("traps      AppBar applies surfaceTint at elevation 3"
                      "\n           for 2\n", found)

    def test_a_path_nothing_matched_still_gets_its_none_line(self):
        found = joined(self.NOTE, self.THEME, traps=(TRAP,))

        self.assertIn("           none bind this path\n           for 1",
                      found)

    def test_each_path_reaching_no_slice_says_which_answer_it_got(self):
        """Outside every registry and unowned are two answers."""
        found = joined(self.NOTE, "doc/security.md",
                       "frontend/lib/nowhere/thing.dart")

        self.assertIn("outside every registry — no registry root covers "
                      "this path\n           for 2", found)
        self.assertIn("owns this path\n           for 3", found)

    def test_a_slice_only_some_paths_reach_names_them(self):
        found = joined(self.NOTE, self.THEME)

        self.assertIn("slice      frontend/core  Shared plumbing\n"
                      "           for 2\n", found)

    def test_ten_paths_or_more_align_their_numbers_on_the_right(self):
        queries = [f"frontend/lib/notes/f{number}.dart"
                   for number in range(1, 11)]

        header = joined(*queries).splitlines()[:10]

        self.assertEqual(" 1  frontend/lib/notes/f1.dart", header[0])
        self.assertEqual("10  frontend/lib/notes/f10.dart", header[9])

    def test_a_run_of_three_or_more_numbers_is_written_as_a_range(self):
        notes = [f"frontend/lib/notes/f{number}.dart" for number in range(5)]

        found = joined(notes[0], notes[1], self.THEME, *notes[2:])

        self.assertIn("slice      frontend/notes  Notes, and the editor\n"
                      "           for 1, 2, 4–6\n", found)

    def test_a_long_list_of_numbers_wraps_inside_the_block(self):
        """Every other path of seventy is 35 numbers, no run among them."""
        queries = [query for number in range(35)
                   for query in (f"frontend/lib/notes/f{number}.dart",
                                 f"frontend/lib/core/theme/c{number}.dart")]

        found = joined(*queries).splitlines()

        self.assertLessEqual(max(len(line) for line in found), 79)
        start = found.index("slice      frontend/notes  Notes, and the "
                            "editor")
        self.assertTrue(found[start + 1].startswith("           for 1, 3, "))
        self.assertRegex(found[start + 2], r"^ {15}\d")


class PassedOverTest(unittest.TestCase):
    """The root's file a relative path passed over, noted in the block."""

    NOTE = "frontend/lib/notes/note_service.dart"
    THEME = "frontend/lib/core/theme/colours.dart"
    OTHER = Path("/repo/lib/core/theme/colours.dart")

    def placed(self, typed: str, form: str,
               passed_over: Path | None = None) -> Placed:
        return Placed(typed, form, passed_over)

    def test_the_note_goes_under_the_path_it_concerns(self):
        found = [answer(query, corpus(), architecture(), {})
                 for query in (self.NOTE, self.THEME)]

        written = lines(found, [self.placed("notes/note_service.dart",
                                            self.NOTE),
                                self.placed("lib/core/theme/colours.dart",
                                            self.THEME, self.OTHER)])

        self.assertEqual(f"2  {self.THEME}", written[1])
        self.assertTrue(written[2].startswith(
            "   also: lib/core/theme/colours.dart from the root is"))
        self.assertTrue(written[3].startswith(f"         {self.OTHER};"))
        self.assertEqual("", written[4])
        self.assertLessEqual(max(len(line) for line in written), 79)

    def test_two_spellings_passing_over_one_file_note_it_once(self):
        found = [answer(self.THEME, corpus(), architecture(), {})]

        written = lines(found, [
            self.placed("lib/core/theme/colours.dart", self.THEME,
                        self.OTHER),
            self.placed("./lib/core/theme/colours.dart", self.THEME,
                        self.OTHER)])

        self.assertEqual(1, sum(line.lstrip().startswith("also:")
                                for line in written))
        self.assertTrue(written[1].startswith(
            "also: lib/core/theme/colours.dart from the root is"))

    def test_a_path_with_nothing_passed_over_prints_as_before(self):
        found = [answer(self.NOTE, corpus(), architecture(), {})]

        written = lines(found, [self.placed("note_service.dart",
                                            self.NOTE)])

        self.assertEqual([self.NOTE, ""], written[:2])


class EachItemIsItsOwnTest(unittest.TestCase):
    """Items that share a field are still two items."""

    NOTE = "frontend/lib/notes/note_service.dart"

    def test_two_registries_with_a_slice_of_one_id_print_both(self):
        server_notes = Slice(id="notes", title="Notes on the server",
                             owns=("backend/src/main/notes/**",),
                             registry="backend",
                             path="backend/doc/slices/notes/meta.yml")

        found = joined(self.NOTE, "backend/src/main/notes/Note.kt",
                       slices=(NOTES, server_notes))

        self.assertIn("frontend/notes  Notes, and the editor\n"
                      "           for 1", found)
        self.assertIn("backend/notes  Notes on the server\n"
                      "           for 2", found)

    def test_two_records_of_one_area_print_both(self):
        found = block(self.NOTE,
                      records=(record("ADR-0009", "frontend/lib/notes/**"),
                               record("ADR-0010", "frontend/lib/**")))

        self.assertIn("ADR-0009", found)
        self.assertIn("ADR-0010", found)

    def test_two_tasks_of_one_status_print_both(self):
        found = block(self.NOTE, tasks=(task("F055", "frontend/lib/**"),
                                        task("F056", "frontend/lib/**")))

        self.assertIn("F055", found)
        self.assertIn("F056", found)

    def test_two_traps_on_one_page_print_both(self):
        second = Trap(path=TRAP.path, line=80,
                      title="The theme is read once, at start-up",
                      anchor="the-theme-is-read-once-at-start-up",
                      binds=TRAP.binds, body="Restart to see it.",
                      fields=TRAP.fields)

        found = block("frontend/lib/core/theme/colours.dart",
                      traps=(TRAP, second))

        self.assertIn(TRAP.title, found)
        self.assertIn(second.title, found)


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


class ProjectCommandTestCase(unittest.TestCase):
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

    def run_command(self, *argv, where: Path = PROJECT) -> tuple[int, str]:
        code, output, _ = self.run_with_errors(*argv, where=where)
        return code, output

    def run_with_errors(self, *argv,
                        where: Path = PROJECT) -> tuple[int, str, str]:
        out, err = StringIO(), StringIO()
        here = os.getcwd()
        os.chdir(where)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, out.getvalue(), err.getvalue()


class CommandTest(ProjectCommandTestCase):

    def test_a_path_in_the_project_finds_its_slice_and_its_records(self):
        code, output = self.run_command("context", "lib/notes/note.dart")

        self.assertEqual(code, EXIT_OK)
        self.assertIn("app/notes", output)
        self.assertIn("ADR-0001", output)
        self.assertIn("doc/slices/notes/notes.md", output)

    def test_several_paths_at_once_are_one_numbered_block(self):
        code, output = self.run_command(
            "context", "lib", "doc/areas.yml", "nowhere/at/all.txt")

        self.assertEqual(code, EXIT_OK)
        self.assertTrue(output.startswith(
            "1  lib\n2  doc/areas.yml\n3  nowhere/at/all.txt\n\n"))

    def test_two_paths_in_one_slice_print_its_reach_once(self):
        _, output = self.run_command("context", "lib/notes/note.dart",
                                     "lib/notes")

        self.assertEqual(1, output.count("may reach"))

    def test_the_json_keeps_one_entry_per_path(self):
        _, output = self.run_command("context", "lib/notes/note.dart",
                                     "lib/notes", "--json")
        found = json.loads(output)["paths"]

        self.assertEqual(["lib/notes/note.dart", "lib/notes"],
                         [entry["path"] for entry in found])
        for entry in found:
            with self.subTest(path=entry["path"]):
                self.assertEqual("notes", entry["slices"][0]["id"])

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


class PathFormsTest(ProjectCommandTestCase):
    """Every spelling of one file is one question."""

    QUERY = "lib/notes/note.dart"

    def test_an_absolute_path_inside_answers_as_the_repo_relative_one(self):
        expected = self.run_command("context", self.QUERY)

        found = self.run_command("context", str(PROJECT / self.QUERY))

        self.assertEqual(expected, found)
        self.assertIn("app/notes", found[1])

    def test_a_path_relative_to_a_subdirectory_answers_the_same(self):
        expected = self.run_command("context", self.QUERY)

        found = self.run_command("context", "notes/note.dart",
                                 where=PROJECT / "lib")

        self.assertEqual(expected, found)

    def test_a_repo_relative_path_typed_in_a_subdirectory_answers_the_same(
            self):
        """lib/lib/notes/note.dart is not there; lib/notes/note.dart is."""
        expected = self.run_command("context", self.QUERY)

        found = self.run_command("context", self.QUERY,
                                 where=PROJECT / "lib")

        self.assertEqual(expected, found)

    def test_a_path_neither_reading_finds_is_read_from_here(self):
        """The file about to be written, as a shell would place it."""
        _, output = self.run_command("context", "notes/new.dart",
                                     where=PROJECT / "lib")

        self.assertTrue(output.startswith("lib/notes/new.dart\n"))

    def test_a_new_file_typed_repo_relative_in_a_subdirectory_is_the_roots(
            self):
        """There is no lib/lib/ for lib/new.dart to be written in."""
        _, output = self.run_command("context", "lib/new.dart",
                                     where=PROJECT / "lib")

        self.assertTrue(output.startswith("lib/new.dart\n\n"))

    def test_a_new_file_in_a_new_directory_typed_repo_relative_is_the_roots(
            self):
        """lib/ is the root's; nothing of lib/lib/newdir/ exists."""
        _, output = self.run_command("context", "lib/newdir/x.dart",
                                     where=PROJECT / "lib")

        self.assertTrue(output.startswith("lib/newdir/x.dart\n\n"))

    def test_a_new_bare_name_in_a_subdirectory_is_from_here_unnoted(self):
        _, output = self.run_command("context", "new.dart",
                                     where=PROJECT / "lib")

        self.assertTrue(output.startswith("lib/new.dart\n\n"))

    def test_dot_from_a_subdirectory_is_that_directory_and_notes_nothing(
            self):
        """Nobody means the root by `.`; the root holds it anyway."""
        _, output = self.run_command("context", ".", "./",
                                     where=PROJECT / "lib")

        self.assertTrue(output.startswith("lib\n\n"))
        self.assertNotIn("also:", output)

    def test_a_prefix_spelled_through_a_symlink_answers_the_same(self):
        """The shell's $PWD may be logical while the root is physical."""
        links = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, links, ignore_errors=True)
        (links / "project").symlink_to(PROJECT)
        expected = self.run_command("context", self.QUERY)

        found = self.run_command("context",
                                 str(links / "project" / self.QUERY))

        self.assertEqual(expected, found)

    def test_two_spellings_of_one_file_are_one_answer(self):
        expected = self.run_command("context", self.QUERY)

        found = self.run_command("context", self.QUERY,
                                 str(PROJECT / self.QUERY))

        self.assertEqual(expected, found)

    def test_the_json_keeps_an_entry_for_every_path_given_repeats_too(self):
        _, output = self.run_command("context", "lib", "lib", "--json")

        self.assertEqual(["lib", "lib"],
                         [entry["path"]
                          for entry in json.loads(output)["paths"]])

    def test_a_path_outside_the_checkout_is_refused_by_name(self):
        code, output, errors = self.run_with_errors(
            "context", "/tmp/T025-elsewhere.dart")

        self.assertEqual(EXIT_ERROR, code)
        self.assertEqual("", output)
        self.assertIn("/tmp/T025-elsewhere.dart", errors)
        self.assertIn(str(PROJECT), errors)

    def test_every_outside_path_is_named_and_nothing_is_answered(self):
        code, output, errors = self.run_with_errors(
            "context", self.QUERY, "../elsewhere.dart", "/tmp/other.dart")

        self.assertEqual(EXIT_ERROR, code)
        self.assertEqual("", output)
        self.assertIn("../elsewhere.dart, /tmp/other.dart", errors)

    def test_roady_is_asked_about_the_repo_relative_form(self):
        with patch("cairn_lib.context.cli.touching",
                   wraps=touching) as asked:
            self.run_command("context", "notes/note.dart",
                             where=PROJECT / "lib")

        self.assertEqual([self.QUERY], list(asked.call_args.args[1]))


class PlaceTest(unittest.TestCase):
    """The reading of one path alone, over directories built here."""

    def setUp(self):
        self.parent = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.parent, ignore_errors=True)
        self.root = self.parent / "root"
        (self.root / "lib").mkdir(parents=True)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x\n", encoding="utf-8")

    def form(self, query: str, here: str = ".") -> str | None:
        return place(query, self.root / here, self.root).form

    def test_dot_dot_is_folded_without_the_file_existing(self):
        self.assertEqual("lib/new.dart", self.form("../lib/new.dart",
                                                   here="doc"))

    def test_the_root_itself_is_dot(self):
        self.assertEqual(".", self.form(str(self.root)))

    def test_a_path_leaving_the_root_is_none(self):
        self.assertIsNone(self.form("../sibling/file.dart"))

    def test_a_trailing_slash_is_the_directory(self):
        self.assertEqual("lib/notes", self.form("lib/notes/"))

    def test_the_reading_that_exists_is_the_one_meant(self):
        self.write(self.root / "lib/notes/note.dart")

        self.assertEqual("lib/notes/note.dart",
                         self.form("lib/notes/note.dart", here="lib"))
        self.assertEqual("lib/notes/note.dart",
                         self.form("notes/note.dart", here="lib"))

    def test_a_path_neither_reading_has_any_of_is_from_here(self):
        self.assertEqual("lib/notes/new.dart",
                         self.form("notes/new.dart", here="lib"))

    def test_a_new_bare_name_is_from_here_and_notes_nothing(self):
        """The root's reading reaches nothing either; it is a new name."""
        found = place("NewThing.kt", self.root / "lib", self.root)

        self.assertEqual("lib/NewThing.kt", found.form)
        self.assertIsNone(found.passed_over)

    def test_a_new_file_whose_directory_only_the_root_has_is_the_roots(
            self):
        found = place("lib/new.dart", self.root / "lib", self.root)

        self.assertEqual("lib/new.dart", found.form)
        self.assertIsNone(found.passed_over)

    def test_a_new_file_reaching_deeper_from_the_root_is_the_roots(self):
        """From backend/: backend/src/sync is the root's, newpkg/ is new."""
        (self.root / "backend/src/sync").mkdir(parents=True)

        found = place("backend/src/sync/newpkg/New.kt",
                      self.root / "backend", self.root)

        self.assertEqual("backend/src/sync/newpkg/New.kt", found.form)
        self.assertIsNone(found.passed_over)

    def test_an_existing_file_from_here_beats_a_shorter_reach_from_the_root(
            self):
        """From backend/: the root has a src/ too, and none of the rest."""
        self.write(self.root / "backend/src/sync/Service.kt")
        (self.root / "src").mkdir()

        found = place("src/sync/Service.kt", self.root / "backend",
                      self.root)

        self.assertEqual("backend/src/sync/Service.kt", found.form)
        self.assertIsNone(found.passed_over)

    def test_a_new_file_whose_directory_both_have_is_from_here_noting_the_root(
            self):
        (self.root / "lib/lib").mkdir()

        found = place("lib/new.dart", self.root / "lib", self.root)

        self.assertEqual("lib/lib/new.dart", found.form)
        self.assertEqual(self.root / "lib/new.dart", found.passed_over)

    def test_a_new_file_whose_two_directories_are_one_is_the_roots(self):
        """lib/shared is a link to the root's shared/."""
        (self.root / "shared").mkdir()
        (self.root / "lib/shared").symlink_to(self.root / "shared")

        found = place("shared/new.dart", self.root / "lib", self.root)

        self.assertEqual("shared/new.dart", found.form)
        self.assertIsNone(found.passed_over)

    def test_dot_from_a_subdirectory_is_it_and_passes_nothing_over(self):
        """`.` from lib/ is lib, and the root's `.` holds it."""
        found = place(".", self.root / "lib", self.root)

        self.assertEqual("lib", found.form)
        self.assertIsNone(found.passed_over)

    def test_a_reading_inside_the_roots_passes_nothing_over(self):
        """From lib/, with a lib/lib/: both get one component far, and
        the root's lib holds lib/lib."""
        (self.root / "lib/lib").mkdir()

        found = place("lib", self.root / "lib", self.root)

        self.assertEqual("lib/lib", found.form)
        self.assertIsNone(found.passed_over)

    def test_two_files_both_existing_answer_from_here_keeping_the_other(
            self):
        self.write(self.root / "lib/notes/note.dart")
        self.write(self.root / "lib/lib/notes/note.dart")

        found = place("lib/notes/note.dart", self.root / "lib", self.root)

        self.assertEqual("lib/lib/notes/note.dart", found.form)
        self.assertEqual(self.root / "lib/notes/note.dart",
                         found.passed_over)

    def test_two_readings_that_are_one_file_are_the_roots_spelling(self):
        """lib/shared is a link to the root's shared/."""
        self.write(self.root / "shared/a.dart")
        (self.root / "lib/shared").symlink_to(self.root / "shared")

        found = place("shared/a.dart", self.root / "lib", self.root)

        self.assertIsNone(found.passed_over)
        self.assertEqual("shared/a.dart", found.form)

    def test_a_path_climbing_out_of_the_root_is_not_read_from_the_root(self):
        """From lib/, ../sibling is the root's sibling/ — not the
        directory beside the root that happens to hold the file."""
        self.write(self.parent / "sibling/file.dart")

        self.assertEqual("sibling/file.dart",
                         self.form("../sibling/file.dart", here="lib"))

    def test_a_link_inside_the_checkout_keeps_the_name_it_was_asked_by(self):
        """Lexical first: the records name the path as it is spelled."""
        (self.root / "alias").symlink_to(self.root / "lib")

        self.assertEqual("alias/new.dart", self.form("alias/new.dart"))


def git(directory: Path, *arguments: str) -> None:
    """Run git in ``directory`` under a fixed identity; fail loudly."""
    subprocess.run(["git", "-C", str(directory), "-c", "user.name=Test",
                    "-c", "user.email=test@example.com", *arguments],
                   capture_output=True, text=True, check=True)


class LinkToTheRootsTest(ProjectCommandTestCase):
    """A copy of the fixture as a repository, with ``lib/test`` a link to
    the root's ``test/``. Built in a temporary directory: the link is
    never left in the fixture."""

    def setUp(self):
        super().setUp()
        parent = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, parent, ignore_errors=True)
        self.root = parent / "project"
        shutil.copytree(PROJECT, self.root)
        git(self.root, "init", "--quiet")
        (self.root / "lib/test").symlink_to("../test")

    def test_a_file_reached_through_the_link_is_asked_by_the_roots_name(
            self):
        """The link's spelling, lib/test/…, is in no slice's ``owns``."""
        code, output = self.run_command(
            "context", "test/notes/note_test.dart", where=self.root / "lib")

        self.assertEqual(EXIT_OK, code)
        self.assertTrue(output.startswith("test/notes/note_test.dart\n"))
        self.assertIn("app/notes", output)
        self.assertNotIn("also:", output)


class AnotherCheckoutTest(ProjectCommandTestCase):
    """A copy of the fixture as a repository, with a worktree inside it.

    Built in a temporary directory: a worktree added to the repository
    the suite runs from would be one more checkout of it.
    """

    @classmethod
    def setUpClass(cls):
        cls.parent = Path(tempfile.mkdtemp()).resolve()
        cls.main = cls.parent / "main"
        shutil.copytree(PROJECT, cls.main)
        (cls.main / ".gitignore").write_text(".claude/\n",
                                             encoding="utf-8")
        git(cls.main, "init", "--quiet")
        git(cls.main, "add", "-A")
        git(cls.main, "commit", "--quiet", "-m", "the fixture")
        cls.nested = cls.main / ".claude/worktrees/nested"
        git(cls.main, "worktree", "add", "--quiet", "--detach",
            str(cls.nested))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.parent, ignore_errors=True)

    QUERY = "lib/notes/note.dart"

    def assert_refused(self, *argv, where: Path, naming: str) -> None:
        code, output, errors = self.run_with_errors(*argv, where=where)

        self.assertEqual(EXIT_ERROR, code)
        self.assertEqual("", output)
        self.assertIn("another worktree", errors)
        self.assertIn(naming, errors)

    def test_a_path_in_a_nested_worktree_is_refused_from_the_main_one(self):
        nested_file = str(self.nested / self.QUERY)

        self.assert_refused("context", nested_file, where=self.main,
                            naming=nested_file)

    def test_climbing_into_a_nested_worktree_from_below_is_refused(self):
        climbed = f"../.claude/worktrees/nested/{self.QUERY}"

        self.assert_refused("context", climbed, where=self.main / "lib",
                            naming=climbed)

    def test_the_nested_worktree_answers_for_its_own_files(self):
        code, output = self.run_command("context", self.QUERY,
                                        where=self.nested)

        self.assertEqual(EXIT_OK, code)
        self.assertIn("app/notes", output)

    def test_a_path_naming_two_files_answers_from_here_and_notes_the_other(
            self):
        twin = self.main / "lib" / self.QUERY
        twin.parent.mkdir(parents=True)
        twin.write_text("// the twin\n", encoding="utf-8")
        self.addCleanup(shutil.rmtree, self.main / "lib/lib")

        code, output, errors = self.run_with_errors(
            "context", self.QUERY, where=self.main / "lib")

        self.assertEqual(EXIT_OK, code)
        self.assertTrue(output.startswith(
            f"lib/{self.QUERY}\nalso: {self.QUERY} from the root is"))
        self.assertIn(str(self.main / self.QUERY), output)
        self.assertNotIn("also:", errors)


if __name__ == "__main__":
    unittest.main()
