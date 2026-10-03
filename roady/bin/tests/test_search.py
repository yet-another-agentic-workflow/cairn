"""``roadmap search``: which tasks hold a term, and in which store.

Driven through the real entry point, as ``roady roadmap search``, from
the fixture project, from boards written to a temporary directory, and
from every checkout of a fixture repository with a store beside it.
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from roady_lib.cli import main  # noqa: E402
from roady_lib.configuration import for_directory  # noqa: E402
from roady_lib.exits import EXIT_ERROR, EXIT_OK  # noqa: E402
from test_worktrees import WorktreeFixture  # noqa: E402

PROJECT = Path(__file__).resolve().parent / "project"
STORE = for_directory(PROJECT).store.resolve()


def run_in(where: Path, *argv) -> tuple[int, str, str]:
    """``roady <argv>`` with ``where`` as the working directory."""
    output, errors = io.StringIO(), io.StringIO()
    here = os.getcwd()
    os.chdir(where)
    try:
        with redirect_stdout(output), redirect_stderr(errors):
            code = main(list(argv))
    finally:
        os.chdir(here)
    return code, output.getvalue(), errors.getvalue()


def search_in(where: Path, *argv) -> tuple[int, str, str]:
    return run_in(where, "roadmap", "search", *argv)


class FixtureProjectTest(unittest.TestCase):
    """The fixture store: one task in each tier, each with its own
    abstract."""

    def test_an_archived_task_s_term_is_found_with_id_status_and_title(
            self):
        code, output, errors = search_in(PROJECT, "fixture's F003")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual("F003  done  Write a note\n", output)

    def test_the_store_searched_is_the_first_line_on_stderr(self):
        _, _, errors = search_in(PROJECT, "fixture's F003")

        self.assertEqual(f"store: {STORE}", errors.splitlines()[0])

    def test_case_does_not_matter_in_the_term_or_the_file(self):
        _, output, _ = search_in(PROJECT, "FIXTURE'S f003")

        self.assertEqual("F003  done  Write a note\n", output)

    def test_no_match_is_an_empty_answer_naming_the_store(self):
        code, output, errors = search_in(PROJECT, "held by no task")

        self.assertEqual(EXIT_OK, code)
        self.assertEqual("", output)
        self.assertEqual(
            [f"store: {STORE}",
             f"no task in {STORE} holds 'held by no task'"],
            errors.splitlines())

    def test_every_tier_is_searched_and_listed_by_id(self):
        _, output, _ = search_in(PROJECT, "the fixture's")

        self.assertEqual(["F001", "F002", "F003"],
                         [line.split()[0] for line in output.splitlines()])

    def test_the_store_directory_answers_as_the_project_does(self):
        from_project = search_in(PROJECT, "fixture's F002")
        from_store = search_in(STORE, "fixture's F002")

        self.assertEqual(from_project, from_store)


class BoardFixture(unittest.TestCase):
    """A store in a temporary directory, with nothing around it."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.parent = Path(directory.name).resolve()
        self.store = self.parent / "roadmap"

    def task(self, tier: str, name: str, status: str,
             files: dict[str, str] | None = None) -> Path:
        """One task directory, with a meta file and whatever else."""
        directory = self.store / "tasks" / tier / name
        directory.mkdir(parents=True)
        task_id = name.split("-")[0]
        (directory / "00-meta.yml").write_text(
            f"id: {task_id}\ntitle: \"Title of {name}\"\n"
            f"status: {status}\n", encoding="utf-8")
        for relative, text in (files or {}).items():
            path = directory / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return directory

    def search(self, *argv) -> tuple[int, str, str]:
        return search_in(self.store, "--roadmap", str(self.store), *argv)

    def ids(self, output: str) -> list[str]:
        return [line.split()[0] for line in output.splitlines()]


class EveryFileTest(BoardFixture):

    def setUp(self):
        super().setUp()
        self.task("", "F001-described", "ready",
                  {"10-description.md": "Empty the trash on a timer.\n"})
        self.task("backlog", "F002-planned", "backlog",
                  {"30-plan.md": "Then the trash is emptied.\n"})
        self.task("archive", "F003-sketched", "cancelled",
                  {"notes/sketch.md": "A trash can icon.\n"})
        self.task("backlog", "F004-elsewhere", "backlog",
                  {"10-description.md": "Archive a note.\n"})

    def test_a_term_in_a_description_a_plan_or_a_nested_file_is_found(
            self):
        code, output, errors = self.search("trash")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual(["F001", "F002", "F003"], self.ids(output))

    def test_each_line_carries_the_task_s_own_status(self):
        _, output, _ = self.search("trash")

        self.assertEqual(["ready", "backlog", "cancelled"],
                         [line.split()[1] for line in output.splitlines()])

    def test_the_columns_line_up_whatever_the_status(self):
        _, output, _ = self.search("trash")

        starts = {line.index("Title of") for line in output.splitlines()}
        self.assertEqual(1, len(starts), output)


class FixedStringTest(BoardFixture):

    def setUp(self):
        super().setUp()
        self.task("", "T001-dotted", "ready",
                  {"10-description.md": "Rename a.b to c.\n"})
        self.task("", "T002-lettered", "ready",
                  {"10-description.md": "Rename axb to c.\n"})
        self.task("", "T003-grouped", "ready",
                  {"10-description.md": "Keep (trash) as written.\n"})

    def test_a_regular_expression_metacharacter_is_literal(self):
        _, output, _ = self.search("a.b")

        self.assertEqual(["T001"], self.ids(output))

    def test_a_group_is_matched_as_typed(self):
        _, output, _ = self.search("(trash)")

        self.assertEqual(["T003"], self.ids(output))

    def test_an_empty_term_is_refused_rather_than_match_every_task(self):
        code, output, errors = self.search("")

        self.assertEqual(EXIT_ERROR, code)
        self.assertEqual("", output)
        self.assertIn("empty", errors)


class OrderTest(BoardFixture):

    def test_tasks_come_by_id_with_t2_before_t10(self):
        self.task("archive", "T2-old", "done",
                  {"10-description.md": "the sync cursor\n"})
        self.task("", "T10-new", "ready",
                  {"10-description.md": "the sync cursor\n"})

        _, output, _ = self.search("sync cursor")

        self.assertEqual(["T2", "T10"], self.ids(output))

    def test_both_directories_claiming_one_id_are_searched(self):
        self.task("", "B016-reset", "backlog",
                  {"10-description.md": "Reset the pull cursor.\n"})
        self.task("archive", "B016-editor", "done",
                  {"10-description.md": "Reset the pull cursor too.\n"})

        _, output, _ = self.search("pull cursor")

        self.assertEqual(["B016  backlog  Title of B016-reset",
                          "B016  done     Title of B016-editor"],
                         sorted(output.splitlines()))


class NamedStoreTest(BoardFixture):
    """``--roadmap``, which the command gets from the parser class."""

    def setUp(self):
        super().setUp()
        self.task("", "F009-elsewhere", "ready",
                  {"10-description.md": "fixture's F003, quoted\n"})

    def test_the_flag_names_the_store_searched_from_a_project(self):
        code, output, errors = run_in(
            PROJECT, "roadmap", "search", "fixture's F003",
            "--roadmap", str(self.store))

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual(["F009"], self.ids(output))
        self.assertEqual(f"store: {self.store}", errors.splitlines()[0])

    def test_the_flag_answers_where_there_is_no_repository(self):
        outside = self.parent / "nowhere"
        outside.mkdir()

        code, output, errors = run_in(
            outside, "--roadmap", str(self.store), "roadmap", "search",
            "F003")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual(["F009"], self.ids(output))


class EveryCheckoutTest(WorktreeFixture):
    """A store beside the main checkout, searched from each place a
    session may stand: the main checkout, a worktree a harness puts
    inside it, and the store itself."""

    def setUp(self):
        super().setUp()
        self.store = self.repository("roadmap")
        self.claim(self.store, "F001-first")
        # What makes the directory a store a command can run in.
        (self.store / ".cairn").mkdir()
        (self.store / ".cairn" / "roady.yml").write_text(
            "identity: {name: board, email: board@localhost}\n",
            encoding="utf-8")
        self.commit(self.store, "the first task")
        self.main = self.worked("work", "../roadmap")
        self.nested = self.add_worktree(
            self.main, self.main / ".claude" / "worktrees" / "agent1",
            "agent1")

    def test_every_checkout_and_the_store_search_the_same_store(self):
        answers = {where: self.run_in(where, "roadmap", "search",
                                      "title of f001")
                   for where in (self.main, self.nested, self.store)}

        for where, (code, output, errors) in answers.items():
            with self.subTest(where=str(where)):
                self.assertEqual(EXIT_OK, code, errors)
                self.assertEqual("F001  ready  Title of F001\n", output)
                self.assertEqual(f"store: {self.store}",
                                 errors.splitlines()[0])


if __name__ == "__main__":
    unittest.main()
