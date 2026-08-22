"""Tests for what the worked repository holds.

``present_files`` is the one question every check joins its registries
against, so it is asked here of real git repositories built for each
claim. The fixture project under ``project/`` cannot answer these: what
is being asked is what git says about a tree that has just been written
to, and a committed fixture has nothing untracked or deleted in it.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.errors import CairnError  # noqa: E402
from cairn_lib.repository import present_files  # noqa: E402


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


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
