"""A temporary store for the rfc suites, built from the fixture's schema.

Every RFC test needs the same three things — the fixture's ``schema.yml``
with its ``rfc:`` section, a board with a task or two, and RFC headers
that differ from a valid one in exactly the field under test — so they
are built here once. A store is a directory in a temporary directory;
``git=True`` makes it a repository of its own, for the commands that
commit.

Not a test module: ``unittest`` discovers ``test_*.py`` only, and the
suites import this by name from the directory they run in.
"""

from __future__ import annotations

import copy
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402

PROJECT = Path(__file__).resolve().parent / "project"
FIXTURE_STORE = PROJECT / "doc" / "roadmap"
SCHEMA = FIXTURE_STORE / "schema.yml"
VOCABULARY = FIXTURE_STORE / "rfcs" / "vocabulary.yml"

# A header every rule passes: proposed, two options, a human who has not
# answered. A test changes the one field it is about.
VALID = {
    "id": None,
    "title": "Keep deleted notes",
    "why": "Users lose notes they deleted by mistake.",
    "signals": ["users-affected"],
    "state": "proposed",
    "tasks": ["F001"],
    "blocks": ["F001"],
    "related": ["P001"],
    "options": [
        {"key": "A", "summary": "Thirty days", "gains": "Notes come back.",
         "costs": "Storage."},
        {"key": "B", "summary": "Forever", "gains": "Nothing is lost.",
         "costs": "More storage."},
    ],
    "recommendation": "A",
    "reviewers": [
        {"perspective": "maintainer", "kind": "human", "role": "required",
         "verdict": "pending"},
    ],
    "answer": None,
    "becomes_artifact": [],
}

# What makes VALID acceptable: an answer, and the human's accept.
ANSWER = {"chosen": "A", "rationale": "Thirty days is enough.",
          "date": "2026-10-04"}


def header(**changed) -> dict:
    """VALID with some fields replaced; a value of ``...`` drops one."""
    built = copy.deepcopy(VALID)
    for key, value in changed.items():
        if value is ...:
            built.pop(key, None)
        else:
            built[key] = value
    return built


def option(key: str) -> dict:
    return {"key": key, "summary": f"Option {key}", "gains": "Some.",
            "costs": "Some."}


def reviewer(perspective="maintainer", kind="human", role="required",
             verdict="pending", **more) -> dict:
    return {"perspective": perspective, "kind": kind, "role": role,
            "verdict": verdict, **more}


def human_accept(option_key: str = "A") -> dict:
    """The maintainer's accept of the option ANSWER chooses, saying who
    wrote it down, as every human verdict has to."""
    return reviewer(verdict="accept", option=option_key,
                    recorded_by="maintainer")


class Store:
    """A store in a temporary directory, removed when the test ends."""

    def __init__(self, test: unittest.TestCase, tasks=("F001", "F002"),
                 vocabulary: bool = True, git: bool = False):
        directory = tempfile.TemporaryDirectory()
        test.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve() / "roadmap"
        self.rfcs = self.root / "rfcs"
        self.rfcs.mkdir(parents=True)
        shutil.copy(SCHEMA, self.root / "schema.yml")
        (self.root / ".cairn").mkdir()
        (self.root / ".cairn" / "roady.yml").write_text(
            "identity:\n  name: roady\n  email: roady@localhost\n",
            encoding="utf-8")
        for task_id in tasks:
            self.task(task_id)
        if vocabulary:
            shutil.copy(VOCABULARY, self.rfcs / "vocabulary.yml")
        if git:
            self.git("init", "--quiet")
            self.git("branch", "-m", "main")
            self.commit("the store")

    def task(self, task_id: str, tier: str = "") -> Path:
        directory = self.root / "tasks" / tier / f"{task_id}-slug"
        directory.mkdir(parents=True)
        (directory / "00-meta.yml").write_text(
            f'id: {task_id}\ntitle: "Task {task_id}"\nstatus: ready\n',
            encoding="utf-8")
        (directory / "10-description.md").write_text(
            f"# {task_id}\n", encoding="utf-8")
        return directory

    def rfc(self, rfc_id: str, slug: str = "a-question",
            **changed) -> Path:
        """Write an RFC whose header is VALID with ``changed``."""
        written = header(**changed)
        if "id" in written and written["id"] is None:
            written["id"] = rfc_id
        return self.raw(f"{rfc_id}-{slug}", yaml.safe_dump(
            written, sort_keys=False, allow_unicode=True))

    def raw(self, name: str, text: str) -> Path:
        """Write an RFC directory whose header is exactly ``text``."""
        directory = self.rfcs / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "00-meta.yml").write_text(text, encoding="utf-8")
        (directory / "10-body.md").write_text("# Body\n", encoding="utf-8")
        return directory

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True)
        return completed.stdout.strip()

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", message)

    def run(self, *argv: str) -> tuple[int, str, str]:
        """The real entry point, run inside this store."""
        return run_in(self.root, *argv)


def run_in(where: Path, *argv: str) -> tuple[int, str, str]:
    """Drive ``main`` with ``where`` as the working directory."""
    output, errors = io.StringIO(), io.StringIO()
    here = os.getcwd()
    os.chdir(where)
    try:
        with redirect_stdout(output), redirect_stderr(errors):
            code = main(list(argv))
    finally:
        os.chdir(here)
    return code, output.getvalue(), errors.getvalue()
