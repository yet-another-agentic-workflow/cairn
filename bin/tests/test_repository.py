"""Tests for what the worked repository holds.

``present_files`` is the one question every check joins its registries
against, so it is asked here of real git repositories built for each
claim. The fixture project under ``project/`` cannot answer these: what
is being asked is what git says about a tree that has just been written
to, and a committed fixture has nothing untracked or deleted in it.

``worktrees`` is asked of a repository with worktrees added to it in a
temporary directory — never of this repository, which would have one
added to the checkout the suite is run from.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.errors import CairnError  # noqa: E402
from cairn_lib.repository import present_files, worktrees  # noqa: E402


def git(directory: Path, *arguments: str) -> str:
    """Run git in ``directory`` under a fixed identity; fail loudly."""
    completed = subprocess.run(
        ["git", "-C", str(directory), "-c", "user.name=Test",
         "-c", "user.email=test@example.com", *arguments],
        capture_output=True, text=True, check=True,
    )
    return completed.stdout.strip()


class PresentFilesTest(unittest.TestCase):
    """The working tree's answer, against a git repository of its own."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "--quiet")

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def write(self, name: str, content: str = "x\n") -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "the tree as it was")

    def answer(self) -> tuple[str, ...]:
        return tuple(path.as_posix() for path in present_files(self.root))

    def test_a_file_written_and_never_staged_is_in_the_answer(self):
        self.write("committed.md")
        self.commit()
        self.write("doc/written_this_session.md")

        self.assertIn("doc/written_this_session.md", self.answer())

    def test_a_path_only_the_index_still_holds_is_not_in_the_answer(self):
        self.write("kept.md")
        self.write("removed.md")
        self.commit()
        (self.root / "removed.md").unlink()

        self.assertEqual(("kept.md",), self.answer())

    def test_a_path_gitignore_covers_is_not_in_the_answer(self):
        self.write(".gitignore", "build/\n")
        self.write("build/generated.dart")
        self.write("lib/written.dart")

        self.assertNotIn("build/generated.dart", self.answer())
        self.assertIn("lib/written.dart", self.answer())

    def test_the_answer_is_sorted_whatever_order_git_returned(self):
        self.write("b_committed.md")
        self.write("d_committed.md")
        self.commit()
        self.write("a_written.md")
        self.write("c_written.md")

        answer = self.answer()

        self.assertEqual(tuple(sorted(answer)), answer)

    def test_a_directory_that_is_not_a_working_tree_is_an_error(self):
        with tempfile.TemporaryDirectory() as outside:
            with self.assertRaises(CairnError):
                present_files(Path(outside))


class WorktreesTest(unittest.TestCase):
    """A main checkout, one worktree nested in it and one beside it."""

    def setUp(self):
        self.parent = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.parent, ignore_errors=True)
        self.main = self.parent / "main"
        self.main.mkdir()
        git(self.main, "init", "--quiet")
        git(self.main, "commit", "--quiet", "--allow-empty", "-m", "one")
        self.nested = self.main / ".claude" / "worktrees" / "nested"
        self.sibling = self.parent / "sibling"
        for worktree in (self.nested, self.sibling):
            git(self.main, "worktree", "add", "--quiet", "--detach",
                str(worktree))

    def test_every_worktree_answers_with_the_main_one_first(self):
        for asked in (self.main, self.nested, self.sibling):
            with self.subTest(asked=asked.name):
                listed = worktrees(asked)

                self.assertEqual(self.main, listed.main)
                self.assertEqual(self.main, listed.checkouts[0])
                self.assertEqual({self.main, self.nested, self.sibling},
                                 set(listed.checkouts))

    def test_a_nested_worktree_holds_its_own_directories(self):
        """It is inside the main checkout too; the deepest one wins."""
        listed = worktrees(self.main)

        self.assertEqual(self.nested,
                         listed.holding(self.nested / "frontend"))
        self.assertEqual(self.main, listed.holding(self.main / "frontend"))

    def test_a_directory_in_no_worktree_is_held_by_none(self):
        self.assertIsNone(worktrees(self.main).holding(self.parent))

    def test_a_directory_keeps_its_place_in_another_worktree(self):
        listed = worktrees(self.main)

        self.assertEqual(self.main / "sub" / "dir",
                         listed.counterpart(self.nested / "sub" / "dir",
                                            self.main))
        self.assertEqual(self.sibling / "sub",
                         listed.counterpart(self.main / "sub",
                                            self.sibling))

    def test_a_bare_main_is_no_main_and_no_checkout(self):
        bare = self.parent / "bare.git"
        git(self.parent, "clone", "--quiet", "--bare", str(self.main),
            str(bare))
        attached = self.parent / "attached"
        git(bare, "worktree", "add", "--quiet", "--detach", str(attached))

        listed = worktrees(attached)

        self.assertIsNone(listed.main)
        self.assertEqual((attached,), listed.checkouts)

    def test_a_directory_in_no_repository_is_an_error(self):
        with tempfile.TemporaryDirectory() as outside:
            with self.assertRaises(CairnError):
                worktrees(Path(outside))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
