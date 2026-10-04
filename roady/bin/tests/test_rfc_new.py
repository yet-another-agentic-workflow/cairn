"""Creating an RFC and finding one: ``rfc new``, ``rfc path``, the ids.

Each test that writes builds a store with a git repository of its own,
because the id is a question about every branch and working tree of
that repository, and the commit is the command's to make.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rfc_store import Store, run_in  # noqa: E402
from roady_lib.documents import parse  # noqa: E402
from roady_lib.rfc.ids import rfc_sweep  # noqa: E402
from roady_lib.rfc.loading import load_rfc_schema  # noqa: E402
from roady_lib.task.ids import sweep  # noqa: E402


def new(store: Store, *more: str) -> tuple[int, str, str]:
    return store.run("rfc", "new", "--slug", "a-question",
                     "--title", 'Keep "deleted" notes', *more)


class NextFreeIdTest(unittest.TestCase):

    def test_the_id_is_one_past_the_highest_anywhere_and_gaps_stay(self):
        store = Store(self, git=True)
        store.rfc("RFC001")
        store.commit("RFC001 on main")
        store.git("switch", "--quiet", "-c", "elsewhere")
        store.rfc("RFC007")
        store.commit("RFC007 on a branch")
        store.git("switch", "--quiet", "main")
        store.rfc("RFC003")                    # in the working tree only

        code, output, errors = new(store, "--dry-run")

        self.assertEqual(0, code, errors)
        self.assertTrue(output.startswith(
            "RFC008: next free; 1 branch and 1 working tree claim "
            "3 ids"), output)

    def test_the_first_rfc_is_001(self):
        store = Store(self, git=True)

        _, output, _ = new(store, "--dry-run")

        self.assertTrue(output.startswith("RFC001: next free"), output)


class TasksAndRfcsClaimApartTest(unittest.TestCase):

    def setUp(self):
        self.store = Store(self, tasks=("F001", "F002"), git=True)
        self.store.rfc("RFC009")
        (self.store.root / "tasks" / "RFC042-not-a-task").mkdir()
        (self.store.rfcs / "F050-not-an-rfc").mkdir()
        self.store.commit("both kinds, each in the other's directory")

    def test_an_rfc_directory_is_never_a_task_claim(self):
        claimed = sweep(self.store.root, "tasks").claimed_ids

        self.assertEqual(("F001", "F002"), claimed)

    def test_a_task_directory_is_never_an_rfc_claim(self):
        claimed = rfc_sweep(self.store.root, "rfcs", "RFC").claimed_ids

        self.assertEqual(("RFC009",), claimed)

    def test_task_new_allocates_as_before(self):
        code, output, errors = self.store.run(
            "task", "new", "--type", "F", "--slug", "probe",
            "--title", "Probe", "--dry-run")

        self.assertEqual(0, code, errors)
        self.assertTrue(output.startswith("F003: next free F;"), output)


class TheSkeletonTest(unittest.TestCase):

    def setUp(self):
        self.store = Store(self, git=True)
        code, self.output, errors = new(self.store)
        self.assertEqual(0, code, errors)
        self.directory = self.store.rfcs / "RFC001-a-question"

    def test_the_header_has_every_schema_key_in_order(self):
        schema = load_rfc_schema(self.store.root)
        text = (self.directory / "00-meta.yml").read_text(encoding="utf-8")

        keys = [line.split(":")[0] for line in text.splitlines()]

        self.assertEqual([field.name for field in schema.header.fields],
                         keys)

    def test_only_the_id_the_title_and_draft_are_filled(self):
        text = (self.directory / "00-meta.yml").read_text(encoding="utf-8")

        header = parse(text)

        filled = {key: value for key, value in header.items()
                  if value not in (None, [])}
        self.assertEqual({"id": "RFC001",
                          "title": 'Keep "deleted" notes',
                          "state": "draft"}, filled)
        self.assertEqual([], header["options"])
        self.assertIsNone(header["answer"])

    def test_the_body_has_the_schema_headings(self):
        text = (self.directory / "10-body.md").read_text(encoding="utf-8")

        headings = [line for line in text.splitlines()
                    if line.startswith("#")]

        self.assertEqual(['# Keep "deleted" notes', "# Background",
                          "# Discussion", "# Reviews"], headings)

    def test_a_new_rfc_passes_the_check_but_for_its_option_count(self):
        code, output, _ = self.store.run("rfc", "check")

        self.assertEqual(0, code, output)
        self.assertIn("1 RFC read: 0 errors, 1 warning", output)


class WritingTest(unittest.TestCase):

    def test_a_dry_run_writes_nothing(self):
        store = Store(self, git=True)

        code, output, _ = new(store, "--dry-run")

        self.assertEqual(0, code)
        self.assertIn("would create ", output)
        self.assertEqual([], list(store.rfcs.glob("RFC*")))
        self.assertEqual("", store.git("status", "--porcelain"))

    def test_a_run_commits_the_new_directory_alone(self):
        store = Store(self, git=True)
        staged = store.root / "tasks" / "F001-slug" / "40-log.md"
        staged.write_text("somebody else's\n", encoding="utf-8")
        store.git("add", "--", str(staged))
        untracked = store.root / "notes.txt"
        untracked.write_text("mine\n", encoding="utf-8")

        code, output, errors = new(store)

        self.assertEqual(0, code, errors)
        committed = store.git("show", "--name-only", "--format=",
                              "HEAD").splitlines()
        self.assertEqual(["rfcs/RFC001-a-question/00-meta.yml",
                          "rfcs/RFC001-a-question/10-body.md"], committed)
        self.assertEqual(["A  tasks/F001-slug/40-log.md", "?? notes.txt"],
                         store.git("status", "--porcelain").splitlines())
        self.assertIn("  carried 00-meta.yml, 10-body.md\n  left nothing",
                      output)

    def test_the_commit_is_made_as_the_store_identity(self):
        store = Store(self, git=True)

        new(store)

        self.assertEqual("roady <roady@localhost>",
                         store.git("log", "-1", "--format=%an <%ae>"))
        self.assertEqual("chore(roadmap): create RFC001",
                         store.git("log", "-1", "--format=%s"))

    def test_a_slug_a_directory_could_not_be_named_is_refused(self):
        store = Store(self, git=True)

        code, output, errors = store.run(
            "rfc", "new", "--slug", "Not A Slug", "--title", "A")

        self.assertEqual(1, code)
        self.assertEqual("", output)
        self.assertIn("not a slug", errors)


class ReviewRoundOneTest(unittest.TestCase):
    """What the first review found the writer did not prove."""

    def test_another_rfcs_staged_and_dirty_files_stay_out(self):
        store = Store(self, git=True)
        other = store.rfc("RFC001", slug="other")
        store.commit("one RFC")
        (other / "10-body.md").write_text("# Staged\n", encoding="utf-8")
        store.git("add", "--", str(other / "10-body.md"))
        (other / "00-meta.yml").write_text(
            (other / "00-meta.yml").read_text(encoding="utf-8")
            + "# dirty\n", encoding="utf-8")

        code, _, errors = new(store)

        self.assertEqual(0, code, errors)
        self.assertEqual(["rfcs/RFC002-a-question/00-meta.yml",
                          "rfcs/RFC002-a-question/10-body.md"],
                         store.git("show", "--name-only", "--format=",
                                   "HEAD").splitlines())
        self.assertEqual("rfcs/RFC001-other/10-body.md",
                         store.git("diff", "--cached", "--name-only"))
        self.assertEqual("rfcs/RFC001-other/00-meta.yml",
                         store.git("diff", "--name-only"))

    def test_a_title_needing_quoting_reads_back_unchanged(self):
        store = Store(self, git=True)
        title = 'Keep notes: "all" of them # really, \\ and \'this\''

        code, _, errors = store.run("rfc", "new", "--slug", "quoted",
                                    "--title", title)

        self.assertEqual(0, code, errors)
        header = parse((store.rfcs / "RFC001-quoted" / "00-meta.yml")
                       .read_text(encoding="utf-8"))
        self.assertEqual(title, header["title"])
        _, shown, _ = store.run("rfc", "show", "RFC001")
        self.assertTrue(shown.startswith(f"RFC001  {title}\n"), shown)


class PathTest(unittest.TestCase):

    def test_path_prints_the_directory_from_the_store(self):
        store = Store(self)
        store.rfc("RFC002", slug="kept")

        code, output, _ = store.run("rfc", "path", "rfc2")

        self.assertEqual(0, code)
        self.assertEqual(f"{store.rfcs / 'RFC002-kept'}\n", output)

    def test_path_answers_the_same_from_a_checkout_beside_the_store(self):
        store = Store(self)
        store.rfc("RFC002", slug="kept")
        checkout = store.root.parent / "checkout"
        (checkout / ".cairn").mkdir(parents=True)
        (checkout / ".cairn" / "roady.yml").write_text(
            "store: ../roadmap\n", encoding="utf-8")
        store.git("-C", str(checkout), "init", "--quiet")

        from_checkout = run_in(checkout, "rfc", "path", "RFC002")
        from_store = store.run("rfc", "path", "RFC002")

        self.assertEqual(from_store, from_checkout)

    def test_an_id_no_directory_claims_is_an_error(self):
        store = Store(self)

        code, output, errors = store.run("rfc", "path", "RFC009")

        self.assertEqual(1, code)
        self.assertIn("no RFC with id 'RFC009'", errors)


if __name__ == "__main__":
    unittest.main()
