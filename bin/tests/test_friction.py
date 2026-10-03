"""Tests for the friction inbox: what is unjudged, and in what order.

The store is outside every checkout, so there is no fixture project to
point at — a temporary directory *is* the shape the command reads, and
each test builds the store it needs. The repository around it is
temporary too, because ``friction.store`` is the one configuration key
with no default and "this project records no friction" has to stay a
distinguishable answer.

Two properties carry the design and are checked directly: the body of a
report comes back byte for byte, whatever markup it was written in, and
nothing but ``judged`` is ever read out of the ledger. The second is the
one that would rot quietly — a listing that started consulting verdicts
would hide the dismissed item that has recurred, which is the case the
whole inbox exists for.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.cli import main  # noqa: E402
from cairn_lib.configuration import (  # noqa: E402
    CONFIGURATION_DIRECTORY,
    CONFIGURATION_FILE,
    load,
)
from cairn_lib.exits import EXIT_OK  # noqa: E402
from cairn_lib.friction import FrictionError, load_inbox, store_of  # noqa: E402
from cairn_lib.friction import listing  # noqa: E402

A_REPORT = """---
skill:  task-execute
origin: F058
date:   2026-08-16
---

- **The task was `ready` on `main` and `backlog` in the worktree.**
  Time went into preparing a task that was already prepared.
"""


class FrictionTestCase(unittest.TestCase):
    """A temporary repository, and a store beside it."""

    def setUp(self):
        self.store = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.store, ignore_errors=True)
        (self.store / "reports").mkdir()
        self.ledger("version: \"1.0\"\njudged: []\nitems: []\n")
        self.root = self.repository(
            f"friction:\n  store: {self.store}\n")

    def repository(self, text: str) -> Path:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        directory = root / CONFIGURATION_DIRECTORY
        directory.mkdir()
        (directory / CONFIGURATION_FILE).write_text(text,
                                                    encoding="utf-8")
        return root

    def report(self, name: str, text: str) -> Path:
        path = self.store / "reports" / f"{name}.md"
        path.write_text(text, encoding="utf-8")
        return path

    def ledger(self, text: str) -> None:
        (self.store / "ledger.yml").write_text(text, encoding="utf-8")

    def written_on(self, path: Path, day: str) -> None:
        """Set the file's last write to noon of ``day``, local time."""
        moment = datetime.fromisoformat(f"{day}T12:00:00").timestamp()
        os.utime(path, (moment, moment))

    def in_zone(self, zone: str) -> None:
        """Run the rest of the test in ``zone``; the POSIX sign is
        inverted, so ``UTC-14`` is fourteen hours east."""
        if not hasattr(time, "tzset"):
            self.skipTest("the zone can only be set where tzset exists")
        before = os.environ.get("TZ")
        os.environ["TZ"] = zone
        time.tzset()
        self.addCleanup(self.restore_zone, before)

    @staticmethod
    def restore_zone(before: str | None) -> None:
        if before is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = before
        time.tzset()

    def inbox(self, root: Path = None):
        return load_inbox(load(root or self.root))

    def run_command(self, *argv) -> tuple[int, str, str]:
        """Run the real entry point from inside the repository."""
        out, errors = StringIO(), StringIO()
        here = os.getcwd()
        os.chdir(self.root)
        try:
            with redirect_stdout(out), redirect_stderr(errors):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, out.getvalue(), errors.getvalue()


class WhereTheStoreIsTest(FrictionTestCase):

    def test_a_project_declaring_no_store_is_told_so_by_name(self):
        root = self.repository("records:\n  adr: doc/adr\n")

        with self.assertRaises(FrictionError) as raised:
            store_of(load(root))

        message = str(raised.exception)
        self.assertIn("friction.store", message)
        self.assertIn(CONFIGURATION_FILE, message)

    def test_the_store_is_printed_without_the_checkout_in_it(self):
        """A relative '../inbox' resolves; the report paths hang off it."""
        root = self.repository("friction:\n  store: ../inbox\n")

        found = store_of(load(root))

        self.assertNotIn("..", str(found))
        self.assertEqual(root.resolve().parent / "inbox", found)

    def test_the_store_command_prints_it_without_creating_it(self):
        root = self.repository("friction:\n  store: ../nowhere\n")
        self.root = root

        code, output, _ = self.run_command("friction", "store")

        self.assertEqual(EXIT_OK, code)
        self.assertEqual(str(root.resolve().parent / "nowhere"),
                         output.strip())
        self.assertFalse((root.parent / "nowhere").exists())

    def test_a_declared_store_that_is_not_there_names_the_path(self):
        root = self.repository("friction:\n  store: ../nowhere\n")

        with self.assertRaises(FrictionError) as raised:
            load_inbox(load(root))

        self.assertIn("nowhere", str(raised.exception))


class ReadingAReportTest(FrictionTestCase):

    def test_the_frontmatter_says_what_ran_and_what_it_was_about(self):
        self.report("task-execute-F058", A_REPORT)

        report, = self.inbox().reports

        self.assertEqual("task-execute-F058", report.id)
        self.assertEqual("task-execute", report.skill)
        self.assertEqual("F058", report.origin)
        self.assertEqual("2026-08-16", report.date)

    def test_the_body_comes_back_as_it_was_written(self):
        """Sixteen of the imported sections used '##', one used '#',
        the bullets came in two markers and one item was YAML. Nothing
        parses an item, so every shape survives."""
        body = ("# Friction\n\n* one, with a `*`\n\n```yaml\nitem: two\n"
                "```\n\n- three, with a `-`\n")
        self.report("session-2026-08-18",
                    f"---\nskill: session\norigin: 2026-08-18\n"
                    f"date: 2026-08-18\n---\n\n{body}")

        report, = self.inbox().reports

        self.assertEqual(body.strip("\n"), report.body.strip("\n"))

    def test_a_field_the_frontmatter_leaves_out_is_read_from_the_name(self):
        self.report("task-execute-F059",
                    "---\nskill: task-execute\ndate: 2026-08-16\n---\n\n"
                    "* something\n")

        inbox = self.inbox()

        self.assertEqual("F059", inbox.reports[0].origin)
        self.assertEqual((), inbox.warnings)

    def test_a_file_with_no_frontmatter_is_all_body(self):
        self.report("task-execute-F060", "* what happened\n")

        report, = self.inbox().reports

        self.assertEqual("* what happened", report.body.strip("\n"))

    def test_a_bare_report_named_for_a_task_reads_its_fields(self):
        path = self.report("task-execute-F060", "* what happened\n")
        self.written_on(path, "2026-08-20")

        inbox = self.inbox()
        report, = inbox.reports

        self.assertEqual(("task-execute", "F060", "2026-08-20"),
                         (report.skill, report.origin, report.date))
        self.assertEqual((), inbox.warnings)

    def test_a_bare_report_named_for_a_date_takes_the_date_whole(self):
        """The skill holds hyphens and so does the date."""
        self.report("design-sparring-2026-08-18", "* what happened\n")

        inbox = self.inbox()
        report, = inbox.reports

        self.assertEqual(("design-sparring", "2026-08-18"),
                         (report.skill, report.origin))
        self.assertEqual((), inbox.warnings)

    def test_an_origin_that_is_not_a_task_id_is_after_the_last_hyphen(self):
        self.report("device-check-e6a87a6", "* what happened\n")

        report, = self.inbox().reports

        self.assertEqual(("device-check", "e6a87a6"),
                         (report.skill, report.origin))

    def test_what_the_frontmatter_carries_wins_over_the_name(self):
        path = self.report("task-execute-F061",
                           "---\nskill: task-prepare\norigin: F062\n"
                           "date: 2026-08-16\n---\n\n* x\n")
        self.written_on(path, "2026-09-30")

        report, = self.inbox().reports

        self.assertEqual(("task-prepare", "F062", "2026-08-16"),
                         (report.skill, report.origin, report.date))

    def test_a_name_carrying_no_origin_is_warned_about(self):
        self.report("notes", "* what happened\n")

        inbox = self.inbox()

        self.assertEqual(1, len(inbox.reports))
        self.assertEqual(1, len(inbox.warnings))
        self.assertIn("notes.md", inbox.warnings[0])

    def test_a_name_with_no_hyphen_and_only_a_skill_above_is_warned_about(
            self):
        """The origin is in neither place."""
        self.report("notes", "---\nskill: session\n---\n\n* x\n")

        inbox = self.inbox()

        self.assertEqual(1, len(inbox.warnings))
        self.assertIn("notes.md", inbox.warnings[0])

    def test_a_name_with_no_hyphen_is_fine_when_the_frontmatter_says_both(
            self):
        self.report("notes", "---\nskill: session\norigin: 2026-08-18\n"
                             "---\n\n* x\n")

        inbox = self.inbox()
        report, = inbox.reports

        self.assertEqual(("session", "2026-08-18"),
                         (report.skill, report.origin))
        self.assertEqual((), inbox.warnings)

    def test_digits_that_are_not_a_date_are_split_at_the_last_hyphen(self):
        """Only YYYY-MM-DD is taken whole."""
        self.report("release-check-1-2-3", "* what happened\n")

        report, = self.inbox().reports

        self.assertEqual(("release-check-1-2", "3"),
                         (report.skill, report.origin))

    def test_the_date_of_the_file_is_the_local_day_not_the_utc_one(self):
        """22:00 UTC is already the next day fourteen hours east."""
        path = self.report("task-execute-F064", "* what happened\n")
        moment = datetime(2026, 8, 20, 22, tzinfo=timezone.utc).timestamp()
        os.utime(path, (moment, moment))
        self.in_zone("UTC-14")

        report, = self.inbox().reports

        self.assertEqual("2026-08-21", report.date)

    def test_frontmatter_that_will_not_parse_still_warns(self):
        self.report("task-execute-F063",
                    "---\nskill: [task-execute\n---\n\n* x\n")

        inbox = self.inbox()

        self.assertEqual("task-execute", inbox.reports[0].skill)
        self.assertEqual(1, len(inbox.warnings))
        self.assertIn("will not parse", inbox.warnings[0])

    def test_a_store_with_no_reports_directory_is_an_empty_inbox(self):
        shutil.rmtree(self.store / "reports")

        inbox = self.inbox()

        self.assertEqual((), inbox.reports)
        self.assertIn("no report has been written",
                      " ".join(inbox.warnings))


class WhatIsPendingTest(FrictionTestCase):

    def dated(self, name: str, origin: str, date: str) -> None:
        self.report(name, f"---\nskill: task-execute\norigin: {origin}\n"
                          f"date: {date}\n---\n\n* {origin}\n")

    def test_a_judged_report_is_not_pending(self):
        self.dated("task-execute-F058", "F058", "2026-08-16")
        self.dated("task-execute-F059", "F059", "2026-08-17")
        self.ledger("judged: [task-execute-F058]\n")

        pending = listing.pending(self.inbox())

        self.assertEqual(["task-execute-F059"],
                         [report.id for report in pending])

    def test_the_oldest_report_is_printed_first(self):
        self.dated("task-execute-F061", "F061", "2026-08-18")
        self.dated("task-execute-F058", "F058", "2026-08-16")
        self.dated("task-execute-F059", "F059", "2026-08-17")

        pending = listing.pending(self.inbox())

        self.assertEqual(["F058", "F059", "F061"],
                         [report.origin for report in pending])

    def test_a_report_with_no_date_sorts_by_its_last_write(self):
        """An appended report sorts by the part not read yet."""
        self.dated("task-execute-F058", "F058", "2026-08-16")
        self.dated("task-execute-F061", "F061", "2026-08-18")
        self.written_on(self.report("session-2026-08-01", "* x\n"),
                        "2026-08-17")

        pending = listing.pending(self.inbox())

        self.assertEqual(["task-execute-F058", "session-2026-08-01",
                          "task-execute-F061"],
                         [report.id for report in pending])

    def test_a_judged_id_no_report_carries_is_named(self):
        self.dated("task-execute-F058", "F058", "2026-08-16")
        self.ledger("judged: [task-execute-F058, task-execute-F999]\n")

        self.assertEqual(("task-execute-F999",),
                         listing.forgotten(self.inbox()))


class TheLedgerIsReadForOneThingTest(FrictionTestCase):
    """The boundary the whole design rests on.

    A verdict is per item and one item spans several reports, so a
    listing that filtered on verdicts would hide the dismissed item
    that has recurred — the case the inbox exists for.
    """

    def test_a_dismissed_item_does_not_hide_the_report_naming_it(self):
        self.report("task-execute-F062", A_REPORT)
        self.ledger("version: \"1.0\"\njudged: []\nitems:\n"
                    "  - slug: worktree-lag\n"
                    "    seen_in: [F058, F062]\n"
                    "    verdict: dismissed\n"
                    "    reason: local to one session\n")

        code, output, _ = self.run_command("friction", "list")

        self.assertEqual(EXIT_OK, code)
        self.assertIn("task-execute-F062", output)
        self.assertIn("1 pending, 0 judged", output)

    def test_an_absent_ledger_leaves_everything_pending(self):
        self.report("task-execute-F058", A_REPORT)
        (self.store / "ledger.yml").unlink()

        code, output, errors = self.run_command("friction", "list")

        self.assertEqual(EXIT_OK, code)
        self.assertIn("1 pending, 0 judged", output)
        self.assertIn("no ledger", errors)

    def test_a_ledger_that_will_not_parse_is_read_as_empty(self):
        self.report("task-execute-F058", A_REPORT)
        self.ledger("judged: [oops\n")

        inbox = self.inbox()

        self.assertEqual(frozenset(), inbox.ledger.judged)
        self.assertEqual(1, len(inbox.warnings))

    def test_a_judged_that_is_not_a_list_is_read_as_empty(self):
        self.report("task-execute-F058", A_REPORT)
        self.ledger("judged: task-execute-F058\n")

        inbox = self.inbox()

        self.assertEqual(frozenset(), inbox.ledger.judged)
        self.assertIn("not a list", " ".join(inbox.warnings))


class TheListingTest(FrictionTestCase):

    def test_a_report_prints_its_id_its_date_its_path_and_its_body(self):
        self.report("task-execute-F058", A_REPORT)

        _, output, _ = self.run_command("friction", "list")

        self.assertIn("task-execute-F058", output)
        self.assertIn("2026-08-16", output)
        self.assertIn(str(self.store / "reports"), output)
        self.assertIn("already prepared", output)

    def test_an_empty_inbox_is_an_answer_and_not_a_failure(self):
        code, output, _ = self.run_command("friction", "list")

        self.assertEqual(EXIT_OK, code)
        self.assertEqual("0 pending, 0 judged", output.strip())

    def test_all_shows_what_a_pass_has_already_read(self):
        self.report("task-execute-F058", A_REPORT)
        self.ledger("judged: [task-execute-F058]\n")

        _, pending, _ = self.run_command("friction", "list")
        _, everything, _ = self.run_command("friction", "list", "--all")

        self.assertNotIn("already prepared", pending)
        self.assertIn("already prepared", everything)
        self.assertIn("0 pending, 1 judged", everything)

    def test_paths_prints_one_path_per_line_and_nothing_else(self):
        self.report("task-execute-F058", A_REPORT)

        code, output, _ = self.run_command("friction", "list", "--paths")

        self.assertEqual(EXIT_OK, code)
        self.assertEqual(
            [str(self.store / "reports" / "task-execute-F058.md")],
            output.splitlines())

    def test_the_summary_is_the_last_line_a_reader_keeps(self):
        self.report("task-execute-F058", A_REPORT)
        self.report("task-execute-F059", A_REPORT.replace("F058", "F059"))
        self.ledger("judged: [task-execute-F058]\n")

        _, output, _ = self.run_command("friction", "list")

        self.assertEqual("1 pending, 1 judged",
                         output.strip().splitlines()[-1])

    def test_a_missing_store_is_reported_rather_than_traced(self):
        shutil.rmtree(self.store)

        code, output, errors = self.run_command("friction", "list")

        self.assertNotEqual(EXIT_OK, code)
        self.assertEqual("", output)
        self.assertIn("no friction store", errors)


if __name__ == "__main__":
    unittest.main()
