"""roady run from every checkout of one repository, and from its hook.

A project is worked by several worktrees at once: the main checkout,
worktrees beside it, and worktrees a harness puts inside it. Each must
name the one store the project has, and each must still be the only
repository its own commands work on. A pre-commit hook is the other
place roady runs, and git hands it an environment naming the repository
being committed, which a question about the store must not inherit.

Every repository here is a fixture in a temporary directory. None of
these tests adds a worktree to the repository the suite is run in.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from roady_lib.exits import EXIT_OK  # noqa: E402
from roady_lib.task.cli import EXIT_FINDINGS  # noqa: E402

# Where git puts a linked worktree's own directory, under the shared one.
LINKED_GIT_DIRECTORY = Path(".git") / "worktrees"

# The branch every fixture repository starts on.
MAIN = "main"


class WorktreeFixture(unittest.TestCase):
    """A parent directory holding repositories, built per test."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.parent = Path(directory.name).resolve()

    def git(self, where: Path, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(where), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def repository(self, name: str) -> Path:
        root = self.parent / name
        root.mkdir(parents=True)
        self.git(root, "init", "--quiet")
        self.git(root, "symbolic-ref", "HEAD", f"refs/heads/{MAIN}")
        return root

    def commit(self, where: Path, message: str) -> None:
        self.git(where, "add", "-A")
        self.git(where, "commit", "--quiet", "--allow-empty", "-m",
                 message)

    def claim(self, store: Path, name: str, status: str = "ready") -> None:
        """A task directory, with the metadata a board reads."""
        directory = store / "tasks" / name
        directory.mkdir(parents=True, exist_ok=True)
        task_id = name.split("-")[0]
        (directory / "00-meta.yml").write_text(
            f"id: {task_id}\ntitle: \"Title of {task_id}\"\n"
            f"status: {status}\nmilestone: v1\n", encoding="utf-8")
        self.list_in_milestone(store, task_id)

    def list_in_milestone(self, store: Path, task_id: str) -> None:
        """Keep the board free of findings other than the one asked."""
        meta = store / "milestones" / "v1-slug" / "meta.yml"
        if not meta.is_file():
            meta.parent.mkdir(parents=True)
            meta.write_text("id: v1\ntitle: \"v1\"\nstatus: ready\n"
                            "tasks:\n", encoding="utf-8")
        listed = meta.read_text(encoding="utf-8")
        if f"  - {task_id}\n" not in listed:
            meta.write_text(f"{listed}  - {task_id}\n", encoding="utf-8")

    def worked(self, name: str, store: str) -> Path:
        """A repository roady works on, committed, pointed at ``store``."""
        root = self.repository(name)
        (root / ".cairn").mkdir()
        (root / ".cairn" / "roady.yml").write_text(
            f"store: {store}\n", encoding="utf-8")
        self.commit(root, "the configuration")
        return root

    def add_worktree(self, main: Path, where: Path, branch: str) -> Path:
        self.git(main, "worktree", "add", "--quiet", str(where), "-b",
                 branch)
        return where

    def run_in(self, where: Path, *argv) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(where)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()


class HookEnvironmentTest(WorktreeFixture):
    """`task check` under the environment git gives a pre-commit hook.

    In a linked worktree git exports ``GIT_DIR`` and ``GIT_INDEX_FILE``
    naming the worktree being committed, and a git call inheriting them
    is answered by that repository whatever ``-C`` it names. The store
    is another repository, so its id sweep has to run without them.
    """

    def setUp(self):
        super().setUp()
        self.store = self.repository("store")
        self.claim(self.store, "F001-first")
        self.commit(self.store, "the first task")
        self.git(self.store, "checkout", "--quiet", "-b", "second")
        (self.store / "tasks" / "F001-first").rename(
            self.store / "tasks" / "F001-other")
        self.commit(self.store, "the same id under another name")
        self.git(self.store, "checkout", "--quiet", MAIN)
        main_checkout = self.worked("work", "../store")
        self.worktree = self.add_worktree(
            main_checkout, self.parent / "agent1", "agent1")
        self.linked = main_checkout / LINKED_GIT_DIRECTORY / "agent1"

    def hook_environment(self) -> dict[str, str]:
        """What git exported to the hook in a linked worktree (probed on
        git 2.34: an absolute GIT_DIR and an absolute index)."""
        return {"GIT_DIR": str(self.linked),
                "GIT_INDEX_FILE": str(self.linked / "index")}

    def test_a_duplicate_id_on_a_store_branch_is_found_from_a_shell(self):
        code, output, errors = self.run_in(self.worktree, "task", "check")

        self.assertEqual(EXIT_FINDINGS, code, errors)
        self.assertIn("F001: claimed as", output)

    def test_the_same_duplicate_is_found_under_the_hook_s_environment(
            self):
        with mock.patch.dict(os.environ, self.hook_environment()):
            code, output, errors = self.run_in(self.worktree, "task",
                                               "check")

        self.assertEqual(EXIT_FINDINGS, code, errors)
        self.assertIn("F001: claimed as", output)

    def test_a_work_tree_the_hook_names_does_not_answer_for_the_store(
            self):
        """``GIT_WORK_TREE`` alone moves the top of every tree git is
        asked about to the worked one, and the sweep with it."""
        with mock.patch.dict(os.environ,
                             {"GIT_WORK_TREE": str(self.worktree)}):
            code, output, errors = self.run_in(self.worktree, "task",
                                               "check")

        self.assertEqual(EXIT_FINDINGS, code, errors)
        self.assertIn("F001: claimed as", output)

    def test_an_index_the_hook_names_is_not_where_the_store_stages(self):
        """``GIT_INDEX_FILE`` alone is the index a store write would
        stage into: the worked repository's, which then carries a task
        file into its next commit while the store's own index lags."""
        index = {"GIT_INDEX_FILE": str(self.linked / "index")}
        with mock.patch.dict(os.environ, index):
            code, output, errors = self.run_in(self.worktree, "task",
                                               "review", "F001")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertNotIn("tasks/", self.git(self.worktree, "ls-files"),
                         output)
        self.assertEqual("", self.git(self.store, "status",
                                      "--porcelain"))


class HookIndexTest(WorktreeFixture):
    """The scan reads the index git hands a hook, not the tree's own.

    A commit limited to paths is built from a temporary index git names
    in ``GIT_INDEX_FILE``, and that index — not the one the worktree
    keeps — is what the commit will hold.
    """

    def setUp(self):
        super().setUp()
        store = self.repository("roadmap")
        self.claim(store, "F001-first")
        self.commit(store, "the first task")
        self.main = self.worked("work", "../roadmap")
        (self.main / ".gitignore").write_text("scratch.md\n",
                                              encoding="utf-8")
        self.commit(self.main, "ignore the scratch file")
        (self.main / "scratch.md").write_text(
            "// as ../roadmap/" + "tasks/F001-first/ says\n",
            encoding="utf-8")
        self.index = self.parent / "next-index"

    def stage_in_the_hook_s_index(self, name: str) -> None:
        """What ``git add -f`` does to an index other than the tree's."""
        environment = {**os.environ, "GIT_INDEX_FILE": str(self.index)}
        subprocess.run(["git", "-C", str(self.main), "add", "-f", name],
                       env=environment, capture_output=True, text=True,
                       check=True)

    def test_a_file_only_the_hook_s_index_holds_is_scanned(self):
        self.stage_in_the_hook_s_index("scratch.md")

        with mock.patch.dict(os.environ,
                             {"GIT_INDEX_FILE": str(self.index)}):
            code, output, errors = self.run_in(self.main, "task", "check")

        self.assertEqual(EXIT_FINDINGS, code, errors)
        self.assertIn("scratch.md:1: F001 named by path", output)


class NestedWorktreeTest(WorktreeFixture):
    """A worktree where Claude Code puts one: two levels inside.

    ``store: ../roadmap`` names a sibling of the main checkout. Read
    from ``<main>/.claude/worktrees/agent1`` against the worktree
    itself, it named a directory inside the checkout that was not
    there, and every command — and the hook — failed.
    """

    def setUp(self):
        super().setUp()
        self.store = self.repository("roadmap")
        self.claim(self.store, "F001-first")
        self.commit(self.store, "the first task")
        self.main = self.worked("work", "../roadmap")
        self.nested = self.add_worktree(
            self.main, self.main / ".claude" / "worktrees" / "agent1",
            "agent1")

    def naming_a_task_by_path(self) -> str:
        """A reference as a file in the repository spells it — from the
        declared ``store`` — assembled so this file carries no real
        one."""
        return "// as ../roadmap/" + "tasks/F001-first/ says\n"

    def install_hook_running_check(self) -> None:
        """A pre-commit hook as a project writes one: roady, nothing
        else. In the shared hooks directory, so every worktree runs it."""
        roady = Path(__file__).resolve().parents[1] / "roady"
        hook = self.main / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f"#!/bin/sh\nexec {sys.executable} {roady} "
                        f"task check\n", encoding="utf-8")
        hook.chmod(0o755)

    def test_roadmap_store_prints_the_main_checkout_s_store(self):
        _, from_main, _ = self.run_in(self.main, "roadmap", "store")
        code, from_nested, errors = self.run_in(self.nested, "roadmap",
                                                "store")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual(f"{self.store}\n", from_nested)
        self.assertEqual(from_main, from_nested)

    def test_check_scans_the_nested_worktree_and_not_the_main_one(self):
        (self.nested / "notes.md").write_text(
            self.naming_a_task_by_path(), encoding="utf-8")

        nested_code, nested_output, _ = self.run_in(self.nested, "task",
                                                    "check")
        main_code, main_output, _ = self.run_in(self.main, "task",
                                                "check")

        self.assertEqual(EXIT_FINDINGS, nested_code, nested_output)
        self.assertIn("notes.md:1: F001 named by path", nested_output)
        self.assertEqual(EXIT_OK, main_code, main_output)

    def test_the_same_reference_is_caught_from_both_checkouts(self):
        """The files are one repository's, so the rule is too: a hook
        passing in one worktree what it stops in another is no guard."""
        for tree in (self.main, self.nested):
            (tree / "notes.md").write_text(self.naming_a_task_by_path(),
                                           encoding="utf-8")

        for tree in (self.main, self.nested):
            with self.subTest(tree=tree.name):
                code, output, _ = self.run_in(tree, "task", "check")

                self.assertEqual(EXIT_FINDINGS, code, output)
                self.assertIn("notes.md:1: F001 named by path", output)

    def test_the_flag_naming_the_store_finds_the_same_reference(self):
        """``--roadmap`` replaces the store and not the spelling: the
        files still name it the way the repository declares it."""
        sibling = self.add_worktree(self.main, self.parent / "agent2",
                                    "agent2")
        trees = (self.main, sibling, self.nested)
        for tree in trees:
            (tree / "notes.md").write_text(self.naming_a_task_by_path(),
                                           encoding="utf-8")
        flag = ["--roadmap", str(self.store)]
        positions = {"before the group": [*flag, "task", "check"],
                     "between group and command": ["task", *flag, "check"],
                     "after the command": ["task", "check", *flag]}

        for tree in trees:
            for where, argv in positions.items():
                with self.subTest(tree=tree.name, where=where):
                    code, output, errors = self.run_in(tree, *argv)

                    self.assertEqual(EXIT_FINDINGS, code, errors)
                    self.assertIn("notes.md:1: F001 named by path",
                                  output)

    def test_a_write_from_the_nested_worktree_names_the_store_plainly(
            self):
        """The store is read through the main checkout, as
        ``<main>/../roadmap``; a line naming it that way is one more
        spelling of one directory for a reader to reconcile."""
        code, output, errors = self.run_in(self.nested, "task", "review",
                                           "F001")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertIn(f"git -C {self.store} commit", output)
        self.assertIn(f"{self.store}: committed", output)

    def test_a_commit_through_a_hook_running_check_lands(self):
        self.install_hook_running_check()
        (self.nested / "work.txt").write_text("done\n", encoding="utf-8")
        before = self.git(self.nested, "rev-parse", "HEAD")

        self.commit(self.nested, "the work")

        self.assertNotEqual(before, self.git(self.nested, "rev-parse",
                                             "HEAD"))


class DeclaredAbsoluteStoreTest(WorktreeFixture):
    """``store:`` naming the store outright, which no worktree anchors.

    A file in the repository names such a store the way the
    configuration does, by its absolute path, and that is the spelling
    the scan has to look for from every worktree and under the flag.
    """

    def setUp(self):
        super().setUp()
        self.store = self.repository("roadmap")
        self.claim(self.store, "F001-first")
        self.commit(self.store, "the first task")
        self.main = self.worked("work", str(self.store))
        self.nested = self.add_worktree(
            self.main, self.main / ".claude" / "worktrees" / "agent1",
            "agent1")

    def test_a_reference_by_the_absolute_path_is_found(self):
        reference = f"// as {self.store}/" + "tasks/F001-first/ says\n"
        for tree in (self.main, self.nested):
            (tree / "notes.md").write_text(reference, encoding="utf-8")
        flagged = ("task", "check", "--roadmap", str(self.store))

        for tree in (self.main, self.nested):
            for argv in (("task", "check"), flagged):
                with self.subTest(tree=tree.name, argv=" ".join(argv)):
                    code, output, errors = self.run_in(tree, *argv)

                    self.assertEqual(EXIT_FINDINGS, code, errors)
                    self.assertIn("notes.md:1: F001 named by path",
                                  output)


if __name__ == "__main__":
    unittest.main()
