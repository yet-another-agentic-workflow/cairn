"""Tests for the task group: the lookup, the tiers, the guard, the hook.

No string here writes a task's path out in full — the ones that have to
be found are assembled from the prefix — so that this file does not trip
the check it exercises.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from roady_lib.configuration import (  # noqa: E402
    Identity,
    for_directory,
)
from roady_lib.documents import parse  # noqa: E402
from roady_lib.errors import RoadyError  # noqa: E402
from roady_lib.exits import EXIT_ERROR, EXIT_OK  # noqa: E402
from roady_lib.repository import (  # noqa: E402
    Commit,
    present_files,
    repository_name,
    uncommitted,
    worktree_holding,
)
from roady_lib.roadmap.loading import (  # noqa: E402
    RoadmapError,
    load_roadmap,
)
from roady_lib.roadmap.model import Task  # noqa: E402
from roady_lib.roadmap.schema import (  # noqa: E402
    description_sections,
    id_prefixes,
    load_schema,
    meta_fields,
)
from roady_lib.task.accept import (  # noqa: E402
    ACCEPTS_FROM,
    Landed,
    MAIN_BRANCH,
    BranchState,
    Refusal,
    branch_state,
    perform,
    plan,
    refusals,
)
from roady_lib.task.cli import (  # noqa: E402
    EXIT_FINDINGS,
    EXIT_REFUSED,
    report_allocation,
    report_findings,
    report_landing,
    report_placement,
    report_refusals,
    report_transition,
)
from roady_lib.task.errors import TaskError  # noqa: E402
from roady_lib.task.landing import (  # noqa: E402
    Landing,
    merge_step,
    tidy_steps,
)
from roady_lib.task.landing import refusals as landing_refusals  # noqa: E402
from roady_lib.task.ids import (  # noqa: E402
    BRANCH,
    REMOTE,
    WORKING_TREE,
    Claim,
    Conflict,
    Source,
    Sweep,
    conflicts,
    format_id,
    is_slug,
    next_free,
    parse_id,
    sweep,
    task_id_in,
)
from roady_lib.task.new import (  # noqa: E402
    NEW_STATUS,
    SKELETON_OPTIONAL,
    allocate,
    create,
    render_description,
    render_meta,
)
from roady_lib.task import placement  # noqa: E402
from roady_lib.task.fields import (  # noqa: E402
    EMPTY,
    set_field,
    set_status,
    text_with_field,
)
from roady_lib.task.milestone_list import (  # noqa: E402
    AFTER,
    BEFORE,
    FIRST,
    LAST,
    Position,
    entries,
    insert,
    remove,
)
from roady_lib.task.placement import (  # noqa: E402
    UNPLACED,
    Disagreement,
    Placement,
    Write,
    disagreements,
)
from roady_lib.task.hook import (  # noqa: E402
    HOOKS_DIRECTORY,
    HOOKS_PATH_KEY,
    install_hook,
)
from roady_lib.task.paths import (  # noqa: E402
    EXEMPT,
    Reference,
    path_references,
    task_directory,
)
from roady_lib.task.tiers import (  # noqa: E402
    ARCHIVE_TIER,
    BACKLOG_TIER,
    WORKING_SET_TIER,
    Misplacement,
    misplaced,
    organize,
    tier_for_status,
    tier_of,
)
from roady_lib.task.cli import store_sweep, tasks_prefix  # noqa: E402

# The fixture store this suite is run against: a schema, an epic, a
# milestone and one task in each tier. roady ships without a store of
# its own, and a suite that read whichever store it happened to sit
# beside would assert about somebody else's board.
PROJECT = Path(__file__).resolve().parent / "project"
HERE = for_directory(PROJECT)

# Who a store's own commits are made by, where a test makes one.
IDENTITY = Identity(name="roady", email="roady@localhost")
TASKS_PREFIX = tasks_prefix(HERE)

NAMED_BY_PATH = f"as {TASKS_PREFIX}/F048-editor-control-chrome/ says"
ARCHIVED_BY_PATH = (f"as {TASKS_PREFIX}/{ARCHIVE_TIER}"
                    f"/F048-editor-control-chrome/ says")
PRE_COMMIT_HOOK = Path(HOOKS_DIRECTORY) / "pre-commit"

# A finished task still sitting in the working set, as the drift query
# reports it: both paths relative to the roadmap root.
MISPLACED_T001 = Misplacement(
    task_id="T001", status="done", source="tasks/T001-slug",
    destination=f"tasks/{ARCHIVE_TIER}/T001-slug",
)

# A task and a milestone contradicting each other, as this repository
# really carried it until F063 cleared it.
DISAGREEING_T006 = Disagreement("T006", "names v1; v1 does not list it")

TASK_META = """\
id: {task_id}
title: "Title of {task_id}"
status: {status}
milestone: {milestone}
"""

MILESTONE_META = """\
id: {milestone_id}
title: "Milestone {milestone_id}"
status: ready
tasks:
"""

# A task the reviewer has accepted, and the branch that did the work:
# the two halves every acceptance rule is a function of.
REVIEWED = Task(
    id="T001", name="T001-slug", title="Title of T001",
    status=ACCEPTS_FROM, milestone="v1", epic=None,
    path="tasks/T001-slug",
)

WORK_COMMIT = Commit(
    hash="2cce4b5ff1e0d9c7a06b3f4e8d2a1b0c9e8f7a65",
    message="feat(meta): the work\n\nCloses T001",
)

ON_A_BRANCH = BranchState(
    branch="feat/T001-slug", commits=(WORK_COMMIT,), uncommitted=(),
    behind=0, main_worktree=Path("/elsewhere/keepclone"),
)

# A worktree named after the branch it lives on, with the task's branch
# checked out in it — what `task-execute` leaves behind.
IN_A_WORKTREE = Landing(
    root=Path("/elsewhere/agent1"), branch="feat/T001-slug",
    home_branch="agent1", home_exists=True, home_holder=None,
    main_worktree=Path("/elsewhere/keepclone"), home_reaches_tip=True,
    shares_repository=False,
)


def run_command(*argv) -> tuple[int, str, str]:
    """Drive the real entry point in the fixture project; keep the two
    streams apart.

    Run *in* the project rather than handed ``--roadmap``, because which
    repository a command works on is the working directory's, and that
    is half of what these tests are about.
    """
    output, errors = io.StringIO(), io.StringIO()
    here = os.getcwd()
    os.chdir(PROJECT)
    try:
        with redirect_stdout(output), redirect_stderr(errors):
            code = main(list(argv))
    finally:
        os.chdir(here)
    return code, output.getvalue(), errors.getvalue()


def _git_root() -> Path:
    """The working tree this checkout is, whatever it is called.

    The hook is one per repository and roady is a directory inside
    one, so the hook it is asked about is the repository's, not the
    tool's.
    """
    found = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True, check=True)
    return Path(found.stdout.strip())


def task_meta(task_id: str, status: str = "ready",
              milestone: str = "v1") -> str:
    return TASK_META.format(task_id=task_id, status=status,
                            milestone=milestone)


def write_task(root: Path, task_id: str, status: str = "ready",
               tier: str = WORKING_SET_TIER,
               milestone: str = "v1") -> Path:
    directory = root / "tasks" / tier / f"{task_id}-slug"
    directory.mkdir(parents=True)
    (directory / "00-meta.yml").write_text(
        task_meta(task_id, status, milestone), encoding="utf-8")
    (directory / "10-description.md").write_text(
        f"# {task_id}\n", encoding="utf-8")
    return directory


def write_milestone(root: Path, milestone_id: str, *lines: str) -> Path:
    """A milestone whose ``tasks:`` block is written out verbatim.

    The lines go under the key exactly as given, so a test can put a
    section comment or an odd indentation in the list and assert what
    survives.
    """
    directory = root / "milestones" / f"{milestone_id}-slug"
    directory.mkdir(parents=True)
    meta = directory / "meta.yml"
    listed = "".join(f"{line}\n" for line in lines)
    meta.write_text(MILESTONE_META.format(milestone_id=milestone_id)
                    + listed, encoding="utf-8")
    return meta


class TaskPathTest(unittest.TestCase):
    """A roadmap of its own, so the answer cannot come from this one."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.task = write_task(self.root, "T001")

    def path_of(self, task_id: str) -> tuple[int, str, str]:
        return run_command("task", "path", task_id,
                           "--roadmap", str(self.root))

    def test_it_prints_the_directory_of_the_task_with_that_id(self):
        code, output, _ = self.path_of("T001")

        self.assertEqual(0, code)
        self.assertEqual(str(self.task), output.strip())

    def test_a_sibling_store_answers_with_a_path_that_resolves(self):
        """The declared '../roadmap' arrives with the checkout still in
        it, and stripping the root off that lexically would produce
        '../roadmap/...' — which reads like the repository's own and
        resolves from nowhere but the root, where nobody stands."""
        parent = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, parent, ignore_errors=True)
        store = parent / "roadmap"
        store.mkdir()
        written = write_task(store, "T002")
        repository = parent / "checkout"
        (repository / ".cairn").mkdir(parents=True)
        (repository / ".cairn" / "roady.yml").write_text(
            "store: ../roadmap\n", encoding="utf-8")

        code, output, _ = self.run_in(repository, "task", "path", "T002")

        self.assertEqual(0, code)
        printed = Path(output.strip())
        self.assertTrue(printed.is_absolute(), output)
        self.assertNotIn("..", output)
        self.assertEqual(written.resolve(), printed.resolve())

    def test_it_answers_the_same_from_a_subdirectory(self):
        """Where an agent actually stands is rarely the root."""
        parent = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, parent, ignore_errors=True)
        (parent / "roadmap").mkdir()
        write_task(parent / "roadmap", "T003")
        repository = parent / "checkout"
        (repository / ".cairn").mkdir(parents=True)
        (repository / ".cairn" / "roady.yml").write_text(
            "store: ../roadmap\n", encoding="utf-8")
        inside = repository / "frontend" / "lib"
        inside.mkdir(parents=True)

        _, from_root, _ = self.run_in(repository, "task", "path", "T003")
        _, from_inside, _ = self.run_in(inside, "task", "path", "T003")

        self.assertEqual(from_root, from_inside)
        self.assertTrue(Path(from_inside.strip()).is_dir())

    def run_in(self, where: Path, *argv) -> tuple[int, str, str]:
        """The real entry point, run from a directory of the test's own."""
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(where)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def test_an_id_in_lower_case_finds_the_same_task(self):
        _, upper_case, _ = self.path_of("T001")
        _, lower_case, _ = self.path_of("t001")

        self.assertEqual(upper_case, lower_case)

    def test_an_unknown_id_fails_with_a_message_naming_it(self):
        code, output, errors = self.path_of("T999")

        self.assertEqual(1, code)
        self.assertEqual("", output)
        self.assertIn("T999", errors)
        self.assertNotIn("Traceback", errors)

    def test_an_unknown_id_raises_the_group_s_own_error(self):
        with self.assertRaises(TaskError):
            task_directory("T999", self.root, HERE.root)


class TaskPathAgingTest(unittest.TestCase):
    """`task path` warns, on stderr, and its stdout stays one line.

    This is the command an executor runs — it resolves an id with this
    and never with `roadmap next` — so it is where the warning has to
    reach. Every skill composes `cat "$(roady task path <ID>)"/...`,
    which is why stdout is asserted line by line here.
    """

    EARLIER = "2026-08-12T09:14:03+02:00"
    LATER = "2026-08-20T17:02:11+02:00"

    META = """\
id: {task_id}
title: "Title of {task_id}"
status: {status}
milestone: v1
depends_on: [{depends_on}]
"""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "--quiet")
        self.write("T002", status="done")
        self.write("T001", depends_on=["T002"])
        self.commit(self.EARLIER)

    def git(self, *arguments: str, when: str | None = None) -> str:
        environment = dict(os.environ)
        if when is not None:
            environment["GIT_AUTHOR_DATE"] = when
            environment["GIT_COMMITTER_DATE"] = when
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True, env=environment,
        )
        return completed.stdout.strip()

    def commit(self, when: str) -> None:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "the records", when=when)

    def write(self, task_id: str, status: str = "ready",
              depends_on=(), records=("30-plan.md",)) -> Path:
        directory = self.root / "tasks" / f"{task_id}-slug"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "00-meta.yml").write_text(
            self.META.format(task_id=task_id, status=status,
                             depends_on=", ".join(depends_on)),
            encoding="utf-8")
        (directory / "10-description.md").write_text(
            f"# {task_id}\n", encoding="utf-8")
        for name in records:
            (directory / name).write_text(f"# {task_id} {name}\n",
                                          encoding="utf-8")
        return directory

    def land_the_dependency(self) -> None:
        self.write("T002", status="done",
                   records=("30-plan.md", "50-result.md"))
        self.commit(self.LATER)

    def path_of(self, task_id: str) -> tuple[int, str, str]:
        return run_command("task", "path", task_id,
                           "--roadmap", str(self.root))

    def test_the_warning_goes_to_stderr_and_names_the_pair(self):
        self.land_the_dependency()

        code, output, errors = self.path_of("T001")

        self.assertEqual(EXIT_OK, code)
        self.assertIn("T001", errors)
        self.assertIn("T002", errors)
        self.assertIn("50-result.md", errors)
        self.assertIn(self.EARLIER, errors)
        self.assertIn(self.LATER, errors)

    def test_stdout_is_one_line_whether_or_not_the_plan_aged(self):
        _, before, _ = self.path_of("T001")
        self.land_the_dependency()
        code, after, _ = self.path_of("T001")

        self.assertEqual(EXIT_OK, code)
        self.assertEqual(before, after)
        self.assertEqual(1, len(after.splitlines()))

    def test_a_plan_the_work_has_not_overtaken_says_nothing(self):
        code, output, errors = self.path_of("T001")

        self.assertEqual(EXIT_OK, code)
        self.assertEqual("", errors)
        self.assertEqual(1, len(output.splitlines()))

    def test_a_store_git_cannot_be_asked_about_still_prints_the_path(self):
        """It has one job, and a derived check is not worth a line."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        outside = Path(directory.name)
        shutil.copytree(self.root / "tasks", outside / "tasks")

        code, output, errors = run_command(
            "task", "path", "T001", "--roadmap", str(outside))

        self.assertEqual(EXIT_OK, code)
        self.assertEqual(1, len(output.splitlines()))
        self.assertEqual("", errors)


class CheckIgnoresAnAgedPlanTest(unittest.TestCase):
    """The guard the hook runs never learns that a plan has aged.

    `check` answers EXIT_FINDINGS and `.githooks/pre-commit` runs it, so
    a finding here would refuse a commit — the one thing this warning
    must never do. A project of its own, because `check` takes no
    `--roadmap`: it enforces the convention of the repository it is run
    in, and this asserts what that repository's own guard says.
    """

    EARLIER = "2026-08-12T09:14:03+02:00"
    LATER = "2026-08-20T17:02:11+02:00"

    META = """\
id: {task_id}
title: "Title of {task_id}"
status: {status}
depends_on: [{depends_on}]
"""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / ".cairn").mkdir()
        (self.root / ".cairn" / "roady.yml").write_text(
            "store: doc/roadmap\n", encoding="utf-8")
        self.store = self.root / "doc" / "roadmap"
        self.git("init", "--quiet")
        self.write("T002", "done", tier="archive")
        self.write("T001", "ready", depends_on=["T002"])
        self.commit(self.EARLIER)
        self.write("T002", "done", tier="archive",
                   records=("30-plan.md", "50-result.md"))
        self.commit(self.LATER)

    def git(self, *arguments: str, when: str | None = None) -> str:
        environment = dict(os.environ)
        if when is not None:
            environment["GIT_AUTHOR_DATE"] = when
            environment["GIT_COMMITTER_DATE"] = when
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True, env=environment,
        )
        return completed.stdout.strip()

    def commit(self, when: str) -> None:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "the records", when=when)

    def write(self, task_id: str, status: str, tier: str = "",
              depends_on=(), records=("30-plan.md",)) -> None:
        directory = self.store / "tasks" / tier / f"{task_id}-slug"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "00-meta.yml").write_text(
            self.META.format(task_id=task_id, status=status,
                             depends_on=", ".join(depends_on)),
            encoding="utf-8")
        (directory / "10-description.md").write_text(
            f"# {task_id}\n", encoding="utf-8")
        for name in records:
            (directory / name).write_text(f"# {task_id} {name}\n",
                                          encoding="utf-8")

    def run_in(self, *argv) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(self.root)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def test_the_board_does_report_this_store_s_plan_as_aged(self):
        """Without this the assertion below would pass on any store."""
        code, output, _ = self.run_in("roadmap", "status")

        self.assertEqual(EXIT_OK, code)
        self.assertIn("\u26a0T001", output)

    def test_check_finds_nothing_and_exits_as_it_always_did(self):
        code, output, _ = self.run_in("task", "check")

        self.assertEqual(EXIT_OK, code)
        self.assertEqual("no findings", output.strip())


class PathReferenceScanTest(unittest.TestCase):
    """The matching rules, against a fixture tree and no git at all."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.files: list[Path] = []

    def write(self, name: str, *lines: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines), encoding="utf-8")
        self.files.append(Path(name))

    def scan(self):
        return path_references(self.root, self.files, TASKS_PREFIX)

    def test_it_reports_the_file_the_line_and_the_task(self):
        self.write("frontend/lib/editor.dart",
                   "// a comment", "// another", f"// {NAMED_BY_PATH}")

        found = self.scan()

        self.assertEqual(1, len(found))
        self.assertEqual("frontend/lib/editor.dart", found[0].file)
        self.assertEqual(3, found[0].line)
        self.assertEqual("F048", found[0].task_id)

    def test_a_placeholder_for_any_task_is_not_a_finding(self):
        self.write("doc/reference/task.md",
                   f"{TASKS_PREFIX}/<id>-<slug>/",
                   f"{TASKS_PREFIX}/<task>/00-meta.yml")

        self.assertEqual((), self.scan())

    def test_naming_the_task_directory_itself_is_not_a_finding(self):
        self.write("doc/design-notes/note.md", f"{TASKS_PREFIX}/ holds it")

        self.assertEqual((), self.scan())

    def test_a_tier_in_the_path_is_the_same_finding(self):
        self.write("doc/design-notes/note.md", ARCHIVED_BY_PATH)

        found = self.scan()

        self.assertEqual(1, len(found))
        self.assertEqual("F048", found[0].task_id)

    def test_naming_a_tier_directory_itself_is_not_a_finding(self):
        self.write("doc/design-notes/note.md",
                   f"{TASKS_PREFIX}/{ARCHIVE_TIER}/ holds what is done",
                   f"{TASKS_PREFIX}/{BACKLOG_TIER}/ holds what is not")

        self.assertEqual((), self.scan())

    def test_a_living_task_naming_another_by_path_is_a_finding(self):
        self.write(f"{TASKS_PREFIX}/T001-slug/40-log.md", NAMED_BY_PATH)

        found = self.scan()

        self.assertEqual(1, len(found))
        self.assertEqual("F048", found[0].task_id)

    def test_a_finished_task_keeps_what_it_recorded(self):
        self.write(f"{TASKS_PREFIX}/{ARCHIVE_TIER}/T001-slug/50-result.md",
                   NAMED_BY_PATH)

        self.assertEqual((), self.scan())

    def test_the_file_carrying_the_rule_may_show_what_it_forbids(self):
        self.write(EXEMPT[0], f"wrong: {NAMED_BY_PATH}")

        self.assertEqual((), self.scan())

    def test_a_file_that_is_not_utf_8_is_skipped_rather_than_failing(self):
        path = self.root / "frontend/assets/icon.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\x89PNG\xff\xfe" + NAMED_BY_PATH.encode("utf-16"))
        self.files.append(Path("frontend/assets/icon.png"))

        self.assertEqual((), self.scan())

    def test_a_file_git_lists_but_the_tree_no_longer_holds_is_skipped(self):
        self.files.append(Path("deleted.md"))

        self.assertEqual((), self.scan())


class TierTest(unittest.TestCase):
    """The one function every other tier property falls out of."""

    def test_a_status_that_has_not_started_belongs_in_the_backlog(self):
        self.assertEqual(BACKLOG_TIER, tier_for_status("backlog"))

    def test_every_status_that_ends_a_task_belongs_in_the_archive(self):
        for status in ("done", "deprecated", "cancelled"):
            with self.subTest(status=status):
                self.assertEqual(ARCHIVE_TIER, tier_for_status(status))

    def test_a_status_still_being_worked_belongs_in_the_working_set(self):
        for status in ("ready", "in-progress", "review", "blocked"):
            with self.subTest(status=status):
                self.assertEqual(WORKING_SET_TIER,
                                 tier_for_status(status))

    def test_an_unknown_status_stays_where_it_can_be_seen(self):
        self.assertEqual(WORKING_SET_TIER, tier_for_status("almost-done"))


class TierOfTest(unittest.TestCase):
    """Which tier a loaded task currently sits in."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def task(self, task_id: str, tier: str):
        write_task(self.root, task_id, tier=tier)
        roadmap = load_roadmap(self.root)
        return roadmap.tasks[task_id]

    def test_a_task_at_the_top_level_is_in_the_working_set(self):
        self.assertEqual(WORKING_SET_TIER,
                         tier_of(self.task("T001", WORKING_SET_TIER)))

    def test_a_nested_task_answers_with_the_directory_it_sits_in(self):
        self.assertEqual(ARCHIVE_TIER,
                         tier_of(self.task("T001", ARCHIVE_TIER)))

    def test_a_task_nested_deeper_is_not_mistaken_for_a_tier(self):
        task = self.task("T001", f"{ARCHIVE_TIER}/v1")

        self.assertEqual(f"{ARCHIVE_TIER}/v1", tier_of(task))


class MisplacedTest(unittest.TestCase):
    """The drift query, over a fixture roadmap and no git at all."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def drift(self, *task_ids: str):
        return misplaced(load_roadmap(self.root), task_ids)

    def test_a_task_already_in_its_tier_is_not_a_finding(self):
        write_task(self.root, "T001", "done", ARCHIVE_TIER)
        write_task(self.root, "T002", "ready", WORKING_SET_TIER)
        write_task(self.root, "T003", "backlog", BACKLOG_TIER)

        self.assertEqual((), self.drift())

    def test_a_finding_names_the_task_its_status_and_both_paths(self):
        write_task(self.root, "T001", "done", WORKING_SET_TIER)

        found = self.drift()

        self.assertEqual(1, len(found))
        self.assertEqual("T001", found[0].task_id)
        self.assertEqual("done", found[0].status)
        self.assertEqual("tasks/T001-slug", found[0].source)
        self.assertEqual(f"tasks/{ARCHIVE_TIER}/T001-slug",
                         found[0].destination)

    def test_a_task_promoted_out_of_the_backlog_is_a_finding_too(self):
        write_task(self.root, "T001", "in-progress", BACKLOG_TIER)

        found = self.drift()

        self.assertEqual("tasks/T001-slug", found[0].destination)

    def test_findings_come_back_in_id_order(self):
        write_task(self.root, "T010", "done")
        write_task(self.root, "T002", "done")

        found = self.drift()

        self.assertEqual(["T002", "T010"],
                         [finding.task_id for finding in found])

    def test_naming_ids_asks_about_those_tasks_only(self):
        write_task(self.root, "T001", "done")
        write_task(self.root, "T002", "done")

        found = self.drift("t001")

        self.assertEqual(["T001"], [finding.task_id for finding in found])

    def test_an_unknown_id_is_an_error_rather_than_an_empty_answer(self):
        write_task(self.root, "T001", "done")

        with self.assertRaises(TaskError) as raised:
            self.drift("T999")

        self.assertIn("T999", str(raised.exception))


class OrganizeTest(unittest.TestCase):
    """The mover, against a git repository of its own."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.roadmap_root = self.root / "doc" / "roadmap"
        self.roadmap_root.mkdir(parents=True)
        self.git("init", "--quiet")

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "the tasks as they were")

    def sweep(self, *task_ids: str):
        return organize(load_roadmap(self.roadmap_root), task_ids)

    def test_it_moves_a_task_into_the_tier_its_status_implies(self):
        write_task(self.roadmap_root, "T001", "done")
        self.commit()

        moved = self.sweep()

        self.assertEqual(("T001",),
                         tuple(finding.task_id for finding in moved))
        self.assertTrue((self.roadmap_root / "tasks" / ARCHIVE_TIER
                         / "T001-slug" / "00-meta.yml").is_file())

    def test_it_creates_the_tier_before_the_first_move_into_it(self):
        write_task(self.roadmap_root, "T001", "backlog")
        self.commit()

        self.sweep()

        self.assertTrue((self.roadmap_root / "tasks"
                         / BACKLOG_TIER).is_dir())

    def test_moving_a_task_that_is_already_in_place_does_nothing(self):
        write_task(self.roadmap_root, "T001", "done")
        self.commit()
        self.sweep()

        self.assertEqual((), self.sweep())

    def test_git_sees_the_move_as_a_rename(self):
        write_task(self.roadmap_root, "T001", "done")
        self.commit()

        self.sweep()

        staged = self.git("status", "--short")
        self.assertEqual(2, staged.count("R "), staged)

    def test_history_follows_a_file_across_the_move(self):
        """What the rename is for, and it needs the move committed.

        In this repository the same check is only observable after the
        commit the sweep rides on, which no tool here makes.
        """
        write_task(self.roadmap_root, "T001", "done")
        self.commit()
        self.sweep()
        self.git("commit", "--quiet", "-m", "the sweep")
        moved = (self.roadmap_root / "tasks" / ARCHIVE_TIER / "T001-slug"
                 / "00-meta.yml")

        history = self.git("log", "--follow", "--format=%s", "--",
                           str(moved))

        self.assertEqual(["the sweep", "the tasks as they were"],
                         history.splitlines())

    def test_an_uncommitted_status_edit_does_not_stop_the_move(self):
        directory = write_task(self.roadmap_root, "T001", "ready")
        self.commit()
        meta = directory / "00-meta.yml"
        meta.write_text(meta.read_text().replace("ready", "done"),
                        encoding="utf-8")

        moved = self.sweep()

        self.assertEqual(1, len(moved))

    def test_an_uncommitted_status_edit_is_not_staged_by_the_move(self):
        """The intent-to-add before the move must stay a no-op here.

        A tracked file's edit belongs to whoever made it: the index goes
        on holding the old content, so the move shows as a rename with
        the modification still unstaged beside it.
        """
        directory = write_task(self.roadmap_root, "T001", "ready")
        self.commit()
        meta = directory / "00-meta.yml"
        meta.write_text(meta.read_text().replace("ready", "done"),
                        encoding="utf-8")

        self.sweep()

        staged = self.git("status", "--short")
        self.assertIn("RM", staged)

    def test_it_moves_a_task_directory_git_holds_nothing_of(self):
        """A task written this session, never staged, never committed.

        ``git mv`` alone refuses it — "source directory is empty" — and
        that refusal is what made every writer commit before moving.
        """
        write_task(self.roadmap_root, "T001", "done")

        moved = self.sweep()

        self.assertEqual(("T001",),
                         tuple(finding.task_id for finding in moved))
        self.assertTrue((self.roadmap_root / "tasks" / ARCHIVE_TIER
                         / "T001-slug" / "00-meta.yml").is_file())

    def test_naming_one_task_leaves_the_others_where_they_are(self):
        write_task(self.roadmap_root, "T001", "done")
        write_task(self.roadmap_root, "T002", "done")
        self.commit()

        self.sweep("T001")

        self.assertTrue((self.roadmap_root / "tasks"
                         / "T002-slug").is_dir())


class ReportFindingsTest(unittest.TestCase):
    """What a finding looks like, and what it means for the caller."""

    def report(self, references=(), misplacements=()):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = report_findings(HERE, references, misplacements)
        return code, output.getvalue(), errors.getvalue()

    def test_a_finding_names_its_file_its_line_and_its_task(self):
        _, output, _ = self.report([Reference("lib/editor.dart", 552,
                                              "F048")])

        self.assertEqual("lib/editor.dart:552: F048 named by path",
                         output.strip())

    def test_a_finding_is_an_answer_rather_than_a_failure(self):
        code, _, _ = self.report([Reference("lib/editor.dart", 552,
                                            "F048")])

        self.assertEqual(EXIT_FINDINGS, code)

    def test_what_to_do_instead_stays_off_the_findings(self):
        _, output, errors = self.report([
            Reference("lib/editor.dart", 552, "F048"),
            Reference("test/editor_test.dart", 748, "F048"),
        ])

        self.assertEqual(2, len(output.strip().splitlines()))
        self.assertIn("2 path references", errors)
        self.assertIn("task path", errors)

    def test_a_task_out_of_place_names_where_it_is_and_where_it_goes(self):
        _, output, errors = self.report(misplacements=[MISPLACED_T001])

        self.assertEqual(f"{TASKS_PREFIX}/T001-slug: done, belongs in "
                         f"{TASKS_PREFIX}/{ARCHIVE_TIER}/",
                         output.strip())
        self.assertIn("1 task out of place", errors)
        self.assertIn("task organize", errors)

    def test_the_two_kinds_of_finding_are_one_answer(self):
        code, output, errors = self.report(
            [Reference("lib/editor.dart", 552, "F048")],
            [MISPLACED_T001],
        )

        self.assertEqual(EXIT_FINDINGS, code)
        self.assertEqual(2, len(output.strip().splitlines()))
        self.assertEqual(2, len(errors.strip().splitlines()))


class CheckCommandTest(unittest.TestCase):
    """What the command reports about this repository, and how."""

    def test_it_finds_nothing_here_and_says_so(self):
        code, output, _ = run_command("task", "check")

        self.assertEqual(0, code)
        self.assertEqual("no findings", output.strip())

    def test_no_file_here_names_a_task_by_path(self):
        """The backstop for the routes the hook misses.

        A commit made with ``--no-verify``, or from a clone where the
        hook was never turned on, reaches the test suite anyway.
        """
        found = path_references(HERE.root,
                                present_files(HERE.root),
                                TASKS_PREFIX)

        self.assertEqual((), found, f"{len(found)} path reference(s)")

    def test_every_task_sits_in_the_tier_its_status_implies(self):
        """The same backstop for the tiers.

        A status edited without the move that follows it reaches a
        commit through ``--no-verify`` too.
        """
        found = misplaced(load_roadmap(HERE.store))

        self.assertEqual((), found, f"{len(found)} task(s) out of place")

    def test_no_task_and_milestone_contradict_each_other(self):
        """The same backstop for the fourth rule.

        A milestone edited without the task's own file, or the other
        way round, reaches a commit through ``--no-verify`` too.
        """
        found = disagreements(load_roadmap(HERE.store))

        self.assertEqual((), found, f"{len(found)} disagreement(s)")

    def test_the_pre_commit_hook_is_there_and_can_be_run(self):
        hook = _git_root() / PRE_COMMIT_HOOK

        self.assertTrue(hook.is_file(), f"no hook at {PRE_COMMIT_HOOK}")
        self.assertTrue(os.access(hook, os.X_OK),
                        f"{PRE_COMMIT_HOOK} is not executable")


class CheckOverTheWorkingTreeTest(unittest.TestCase):
    """What ``task check`` scans, against a repository of its own.

    The backstop above reads this repository, where everything has been
    committed for a while. The case that matters is the other one: the
    file an agent wrote a minute ago, which the scan used to reach only
    after somebody had staged it.
    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        (self.root / ".cairn").mkdir()
        (self.root / ".cairn" / "roady.yml").write_text(
            "store: doc/roadmap\n", encoding="utf-8")
        self.store = self.root / "doc" / "roadmap"
        self.store.mkdir(parents=True)
        write_task(self.store, "T001", "ready")
        write_milestone(self.store, "v1", "  - T001")
        self.git("init", "--quiet")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "one task")

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def naming_a_task_by_path(self) -> str:
        """A reference, assembled so this file carries no real one."""
        prefix = (self.store / "tasks").relative_to(self.root).as_posix()
        return f"// as {prefix}/T001-slug/ says\n"

    def check(self) -> tuple[int, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(self.root)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(["task", "check"])
        finally:
            os.chdir(here)
        return code, output.getvalue()

    def test_the_committed_tree_names_no_task_by_path(self):
        code, output = self.check()

        self.assertEqual(0, code, output)

    def test_a_file_written_this_session_naming_a_task_is_reported(self):
        (self.root / "editor.dart").write_text(
            self.naming_a_task_by_path(), encoding="utf-8")

        code, output = self.check()

        self.assertEqual(EXIT_FINDINGS, code, output)
        self.assertIn("editor.dart:1: T001 named by path", output)


class InstallHookTest(unittest.TestCase):
    """Against a repository of its own: this one is never configured."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "--quiet")

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.root), *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def configured_hooks_path(self) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.root), "config", "--local", "--get",
             HOOKS_PATH_KEY],
            capture_output=True, text=True, check=False,
        )
        return completed.stdout.strip()

    def test_it_points_this_repository_at_the_tracked_hooks(self):
        message = install_hook(self.root)

        self.assertEqual(HOOKS_DIRECTORY, self.configured_hooks_path())
        self.assertIn(HOOKS_DIRECTORY, message)

    def test_installing_it_again_changes_nothing_and_says_so(self):
        install_hook(self.root)

        message = install_hook(self.root)

        self.assertEqual(HOOKS_DIRECTORY, self.configured_hooks_path())
        self.assertIn("already", message)

    def test_it_refuses_a_hooks_path_that_belongs_to_something_else(self):
        self.git("config", "--local", HOOKS_PATH_KEY, "other-hooks")

        with self.assertRaises(TaskError) as raised:
            install_hook(self.root)

        self.assertIn("other-hooks", str(raised.exception))
        self.assertEqual("other-hooks", self.configured_hooks_path())


class RefusalTest(unittest.TestCase):
    """The preconditions, over a fixture state and no git at all."""

    def test_a_reviewed_task_on_a_clean_branch_has_nothing_to_refuse(self):
        self.assertEqual((), refusals(REVIEWED, ON_A_BRANCH))

    def test_a_task_that_is_not_in_review_names_both_statuses(self):
        found = refusals(replace(REVIEWED, status="in-progress"),
                         ON_A_BRANCH)

        self.assertEqual(1, len(found))
        self.assertEqual("T001 is in-progress, not review",
                         found[0].reason)

    def test_a_tip_that_main_already_carries_is_refused(self):
        found = refusals(REVIEWED, replace(ON_A_BRANCH, commits=()))

        self.assertEqual(1, len(found))
        self.assertIn("already reachable", found[0].reason)

    def test_an_unclean_tree_is_refused_and_every_path_is_named(self):
        state = replace(ON_A_BRANCH,
                        uncommitted=(" M frontend/lib/app.dart",
                                     "?? scratch.txt"))

        found = refusals(REVIEWED, state)

        self.assertEqual(1, len(found))
        self.assertIn("uncommitted", found[0].reason)
        self.assertEqual(state.uncommitted, found[0].details)

    def test_a_detached_head_is_refused_for_want_of_a_branch(self):
        found = refusals(REVIEWED, replace(ON_A_BRANCH, branch="HEAD"))

        self.assertEqual(1, len(found))
        self.assertIn("detached", found[0].reason)

    def test_every_reason_that_applies_is_reported_at_once(self):
        state = replace(ON_A_BRANCH, commits=(),
                        uncommitted=("?? scratch.txt",))

        found = refusals(replace(REVIEWED, status="ready"), state)

        self.assertEqual(3, len(found))


class AcceptancePlanTest(unittest.TestCase):
    """What the transition would be, decided before anything is written."""

    def test_it_names_the_transition_and_where_the_task_goes(self):
        acceptance = plan(REVIEWED, ON_A_BRANCH)

        self.assertEqual("T001", acceptance.task_id)
        self.assertEqual(ACCEPTS_FROM, acceptance.previous_status)
        self.assertEqual("done", acceptance.status)
        self.assertEqual("tasks/T001-slug", acceptance.source)
        self.assertEqual(f"tasks/{ARCHIVE_TIER}/T001-slug",
                         acceptance.destination)

    def test_the_commit_it_amends_is_the_tip_of_the_branch(self):
        older = Commit(hash="a" * 40, message="feat(meta): the first")
        state = replace(ON_A_BRANCH, commits=(WORK_COMMIT, older))

        acceptance = plan(REVIEWED, state)

        self.assertEqual(WORK_COMMIT, acceptance.tip)
        self.assertEqual(2, acceptance.commit_count)

    def test_the_footer_on_the_first_of_two_commits_still_counts(self):
        tip = Commit(hash="b" * 40, message="test(meta): the tests")
        state = replace(ON_A_BRANCH, commits=(tip, WORK_COMMIT))

        self.assertTrue(plan(REVIEWED, state).closed_by_a_commit)

    def test_a_branch_where_no_commit_names_the_task_is_noticed(self):
        state = replace(ON_A_BRANCH, commits=(
            Commit(hash="c" * 40, message="feat(meta): something else"),))

        self.assertFalse(plan(REVIEWED, state).closed_by_a_commit)


class LandingStepsTest(unittest.TestCase):
    """The commands accepting runs, decided without running any."""

    def steps(self, **state):
        place = replace(IN_A_WORKTREE, **state)
        return ((merge_step(place).rendered,)
                + tuple(step.rendered for step in tidy_steps(place)))

    def test_the_merge_is_addressed_at_the_worktree_holding_main(self):
        self.assertEqual(
            "git -C /elsewhere/keepclone merge --ff-only feat/T001-slug",
            self.steps()[0])

    def test_a_main_that_no_worktree_holds_is_moved_by_fetching(self):
        """A ref nothing has checked out has no worktree to merge in,
        and fetching this repository into itself refuses a
        non-fast-forward exactly as --ff-only does."""
        self.assertEqual(
            "git -C /elsewhere/agent1 fetch . feat/T001-slug:main",
            self.steps(main_worktree=None)[0])

    def test_the_worktree_goes_home_before_the_branch_is_dropped(self):
        """A branch cannot be deleted while it is checked out."""
        _, switch, forward, delete = self.steps()

        self.assertEqual("git -C /elsewhere/agent1 switch agent1", switch)
        self.assertEqual("git -C /elsewhere/agent1 merge --ff-only main",
                         forward)
        self.assertEqual(
            "git -C /elsewhere/agent1 branch --delete feat/T001-slug",
            delete)

    def test_a_plain_checkout_goes_back_to_main_and_stops(self):
        """There is no branch named after the main checkout, so home is
        main — which the merge has already moved."""
        steps = self.steps(home_branch=MAIN_BRANCH)

        self.assertEqual(3, len(steps))
        self.assertNotIn("merge --ff-only main", " ".join(steps[1:]))


class LandingRefusalTest(unittest.TestCase):
    """What is answered before anything is written."""

    def refused(self, **state):
        return landing_refusals(replace(IN_A_WORKTREE, **state))

    def test_a_home_branch_that_does_not_exist_is_refused(self):
        found = self.refused(home_exists=False, home_reaches_tip=False)

        self.assertEqual(1, len(found))
        self.assertIn("no branch 'agent1'", found[0].reason)

    def test_a_home_branch_checked_out_elsewhere_is_refused(self):
        found = self.refused(home_holder=Path("/elsewhere/agent2"))

        self.assertEqual(1, len(found))
        self.assertIn("checked out in", found[0].reason)

    def test_a_home_branch_that_would_not_fast_forward_is_refused(self):
        """It carries commits of its own, so putting the worktree back
        would be a merge or a rebase — and a tool that stops halfway
        through a rebase has left a working tree nobody asked for."""
        found = self.refused(home_reaches_tip=False)

        self.assertEqual(1, len(found))
        self.assertIn("would not fast-forward", found[0].reason)

    def test_a_worktree_that_can_go_home_is_not_refused(self):
        self.assertEqual((), self.refused())


class BranchBehindMainTest(unittest.TestCase):
    """A branch that cannot fast-forward is refused, not rebased."""

    def test_a_branch_behind_main_is_refused_with_the_rebase_to_run(self):
        found = refusals(REVIEWED, replace(ON_A_BRANCH, behind=2))

        self.assertEqual(1, len(found))
        self.assertIn(f"behind {MAIN_BRANCH}", found[0].reason)
        self.assertIn(f"git rebase {MAIN_BRANCH}", found[0].details[0])


class SetStatusTest(unittest.TestCase):
    """One line, and a refusal when it cannot be found exactly once."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.meta = Path(directory.name) / "00-meta.yml"

    def write(self, text: str) -> Path:
        self.meta.write_text(text, encoding="utf-8")
        return self.meta

    def test_it_writes_the_new_status(self):
        self.write(task_meta("T001", status="review"))

        set_status(self.meta, "done")

        self.assertIn("status: done\n",
                      self.meta.read_text(encoding="utf-8"))

    def test_it_returns_the_status_it_replaced(self):
        self.write(task_meta("T001", status="review"))

        self.assertEqual("review", set_status(self.meta, "done"))

    def test_every_other_line_is_left_exactly_as_it_was(self):
        before = self.write(
            'id: T001\ntitle: "A: quoted, tricky"\nstatus: review\n'
            'abstract: >-\n  a block scalar\n  over two lines\n'
        ).read_text(encoding="utf-8")

        set_status(self.meta, "done")

        after = self.meta.read_text(encoding="utf-8")
        self.assertEqual(before.replace("status: review", "status: done"),
                         after)

    def test_a_file_with_no_status_line_is_refused(self):
        self.write("id: T001\ntitle: no status here\n")

        with self.assertRaises(TaskError) as raised:
            set_status(self.meta, "done")

        self.assertIn("no top-level 'status:' line",
                      str(raised.exception))

    def test_a_file_with_two_status_lines_is_refused(self):
        self.write("id: T001\nstatus: review\nstatus: done\n")

        with self.assertRaises(TaskError) as raised:
            set_status(self.meta, "done")

        self.assertIn("2 top-level 'status:' lines", str(raised.exception))

    def test_an_indented_status_belongs_to_something_else(self):
        self.write("id: T001\nstatus: review\nmilestone:\n  status: v1\n")

        self.assertEqual("review", set_status(self.meta, "done"))


class AcceptTransitionTest(unittest.TestCase):
    """The whole transition, against a git repository of its own."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.roadmap_root = self.root / "doc" / "roadmap"
        self.roadmap_root.mkdir(parents=True)
        self.git("init", "--quiet")
        write_task(self.roadmap_root, "T001", ACCEPTS_FROM)
        self.commit("the task as it was")
        self.git("branch", "-m", MAIN_BRANCH)
        self.git("checkout", "--quiet", "-b", "feat/T001-slug")
        self.work("feat(meta): the work\n\nCloses T001")

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", message)

    def work(self, message: str) -> None:
        """One commit of real work, so the branch has a tip to amend."""
        written = len(list(self.root.glob("work-*.txt")))
        (self.root / f"work-{written}.txt").write_text("done\n",
                                                       encoding="utf-8")
        self.commit(message)

    def acceptance(self):
        """What the command decides, read from this repository."""
        roadmap = load_roadmap(self.roadmap_root)
        state = branch_state(self.root)
        return roadmap, plan(roadmap.task("T001"), state)

    def task_directory(self, tier: str) -> Path:
        return self.roadmap_root / "tasks" / tier / "T001-slug"

    def status_in(self, tier: str) -> str:
        meta = self.task_directory(tier) / "00-meta.yml"
        return [line for line in meta.read_text(encoding="utf-8")
                .splitlines() if line.startswith("status:")][0]

    def test_it_sets_the_status_archives_the_task_and_commits(self):
        before = self.git("rev-parse", "HEAD")
        roadmap, acceptance = self.acceptance()

        written = perform(roadmap, acceptance, IDENTITY)

        self.assertEqual("status: done", self.status_in(ARCHIVE_TIER))
        self.assertFalse(self.task_directory(WORKING_SET_TIER).exists())
        self.assertNotEqual(before, written)
        self.assertEqual(written, self.git("rev-parse", "HEAD"))

    def test_the_work_commit_is_left_exactly_as_it_was(self):
        """The store is a repository of its own, and the commit that
        did the work is in another one. Here they are the same
        repository, which is the case that would hide an amend."""
        roadmap, acceptance = self.acceptance()
        before = self.git("rev-parse", "HEAD")

        perform(roadmap, acceptance, IDENTITY)

        self.assertEqual(
            before, self.git("rev-parse", "HEAD~1"))
        self.assertEqual("feat(meta): the work",
                         self.git("log", "-1", "--format=%s", "HEAD~1"))

    def test_the_store_s_commit_is_made_by_the_identity_it_was_given(self):
        roadmap, acceptance = self.acceptance()

        perform(roadmap, acceptance, IDENTITY, ("work@abc1234",))

        self.assertEqual("roady", self.git("log", "-1", "--format=%an"))
        self.assertEqual("roady@localhost",
                         self.git("log", "-1", "--format=%ae"))

    def test_the_store_s_commit_names_the_task_and_the_work(self):
        roadmap, acceptance = self.acceptance()

        perform(roadmap, acceptance, IDENTITY,
                ("keepclone@abc1234", "cairn@def5678"))
        message = self.git("log", "-1", "--format=%B")

        self.assertIn("accept T001", message.splitlines()[0])
        self.assertIn("Work: keepclone@abc1234, cairn@def5678", message)
        self.assertIn("Closes T001", message)

    def test_nothing_is_left_over_for_the_next_commit(self):
        roadmap, acceptance = self.acceptance()

        perform(roadmap, acceptance, IDENTITY)

        self.assertEqual("", self.git("status", "--porcelain"))

    def test_deciding_the_transition_writes_nothing(self):
        """What ``--dry-run`` rests on: only ``perform`` touches disk."""
        before = self.git("rev-parse", "HEAD")

        self.acceptance()

        self.assertEqual(f"status: {ACCEPTS_FROM}",
                         self.status_in(WORKING_SET_TIER))
        self.assertEqual("", self.git("status", "--porcelain"))
        self.assertEqual(before, self.git("rev-parse", "HEAD"))

    def test_reading_a_branch_that_is_refused_changes_nothing(self):
        (self.root / "scratch.txt").write_text("x", encoding="utf-8")
        before = self.git("rev-parse", "HEAD")
        roadmap = load_roadmap(self.roadmap_root)

        found = refusals(roadmap.task("T001"), branch_state(self.root))

        self.assertEqual(1, len(found))
        self.assertEqual(f"status: {ACCEPTS_FROM}",
                         self.status_in(WORKING_SET_TIER))
        self.assertEqual(before, self.git("rev-parse", "HEAD"))

    def test_a_commit_that_fails_leaves_the_edit_and_the_rename_staged(self):
        self.refuse_every_commit()
        before = self.git("rev-parse", "HEAD")
        roadmap, acceptance = self.acceptance()

        with self.assertRaises(RoadyError):
            perform(roadmap, acceptance, IDENTITY)

        self.assertEqual(before, self.git("rev-parse", "HEAD"))
        self.assertEqual("status: done", self.status_in(ARCHIVE_TIER))
        self.assertEqual("", self.git("diff", "--name-only"))
        self.assertNotEqual("", self.git("diff", "--cached",
                                         "--name-only"))

    def test_a_second_commit_becomes_the_tip_and_the_footer_still_holds(
            self):
        self.work("test(meta): the tests")

        _, acceptance = self.acceptance()

        self.assertEqual(2, acceptance.commit_count)
        self.assertEqual("test(meta): the tests", acceptance.tip.subject)
        self.assertTrue(acceptance.closed_by_a_commit)

    def test_a_branch_is_found_where_it_is_checked_out_and_nowhere_else(
            self):
        holder = worktree_holding(self.root, "feat/T001-slug")

        self.assertEqual(self.root.resolve(), Path(holder).resolve())
        self.assertIsNone(worktree_holding(self.root, MAIN_BRANCH))

    def test_the_records_an_execution_wrote_ride_the_commit(self):
        """A task directory is more than its metadata by the time it is
        accepted: the log and the result are untracked, and a plan the
        execution corrected is unstaged. ``git mv`` carries all three on
        disk while staging only what the index already held, so staging
        the status file alone archived the plan as it started and left
        the log and the result in no commit at all."""
        directory = self.task_directory(WORKING_SET_TIER)
        (directory / "30-plan.md").write_text("as planned\n",
                                              encoding="utf-8")
        self.commit("doc(meta): the plan")
        (directory / "30-plan.md").write_text("corrected\n",
                                              encoding="utf-8")
        (directory / "50-result.md").write_text("the result\n",
                                                encoding="utf-8")
        roadmap, acceptance = self.acceptance()

        perform(roadmap, acceptance, IDENTITY)

        self.assertEqual("corrected", self.archived("30-plan.md"))
        self.assertEqual("the result", self.archived("50-result.md"))
        self.assertEqual("", self.git("status", "--porcelain"))

    def archived(self, name: str) -> str:
        """What the accept commit holds for one file of the task."""
        relative = self.task_directory(ARCHIVE_TIER).relative_to(self.root)
        return self.git("show", f"HEAD:{relative.as_posix()}/{name}")

    def refuse_every_commit(self) -> None:
        """A hook that says no, which is what the commit has to survive."""
        hooks = self.root / "hooks"
        hooks.mkdir()
        hook = hooks / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        self.git("config", "--local", "core.hooksPath", str(hooks))


class TransitionCommandTest(unittest.TestCase):
    """The commands every skill ends in, against a store of its own.

    One store is worked by every worktree at once, so what these must
    not do matters as much as what they do: a commit of everything
    staged would carry whatever another agent had staged in the same
    second, under a message about this task.
    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        (self.root / ".cairn").mkdir()
        (self.root / ".cairn" / "roady.yml").write_text(
            "store: doc/roadmap\n", encoding="utf-8")
        self.store = self.root / "doc" / "roadmap"
        self.store.mkdir(parents=True)
        write_task(self.store, "T001", "backlog", tier=BACKLOG_TIER)
        write_task(self.store, "T002", "backlog", tier=BACKLOG_TIER)
        self.git("init", "--quiet")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "two tasks")

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def run_command(self, *argv) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(self.root)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def in_store(self, *parts: str) -> str:
        """A path under the store, as this repository spells it.

        Assembled rather than written out, so that this file does not
        trip the check it exercises.
        """
        prefix = self.store.relative_to(self.root).as_posix()
        return "/".join((prefix, *parts))

    def committed(self) -> list[str]:
        """The files in the tip commit, as the store names them."""
        prefix = self.store.relative_to(self.root).as_posix() + "/"
        return [name.removeprefix(prefix) for name in
                self.git("show", "--name-only", "--format=",
                         "HEAD").split()]

    def test_readying_a_task_moves_it_and_commits_it(self):
        code, output, _ = self.run_command("task", "ready", "T001")

        self.assertEqual(0, code)
        self.assertIn("T001: backlog -> ready", output)
        self.assertIn("committed", output)
        self.assertIn("tasks/T001-slug/00-meta.yml", self.committed())
        self.assertEqual("", self.git("status", "--porcelain"))

    def test_readying_a_task_git_holds_nothing_of_commits_its_content(
            self):
        """The mover marks intent-to-add, which stages an empty blob.

        What has to reach the commit is the file as it is on disk, so
        this asks the commit for the content rather than for the name.
        """
        write_task(self.store, "T003", "backlog", tier=BACKLOG_TIER)

        code, output, _ = self.run_command("task", "ready", "T003")

        self.assertEqual(0, code, output)
        committed = self.git(
            "show", f"HEAD:{self.in_store('tasks', 'T003-slug')}"
                    "/00-meta.yml")
        self.assertIn("status: ready", committed)
        self.assertEqual("", self.git("status", "--porcelain"))

    def test_the_commit_carries_only_this_task(self):
        """The property the whole shape exists for: another agent is
        preparing its own task in the same store at the same moment."""
        other = self.store / "tasks" / BACKLOG_TIER / "T002-slug"
        (other / "30-plan.md").write_text("someone else's plan\n",
                                          encoding="utf-8")
        staged = self.in_store("tasks", BACKLOG_TIER, "T002-slug")
        self.git("add", "--", staged)

        self.run_command("task", "ready", "T001")

        self.assertNotIn("T002", " ".join(self.committed()))
        self.assertIn(f"A  {staged}/30-plan.md",
                      self.git("status", "--porcelain"))

    def test_running_it_again_says_so_and_writes_nothing(self):
        self.run_command("task", "ready", "T001")
        before = self.git("rev-parse", "HEAD")

        code, output, _ = self.run_command("task", "ready", "T001")

        self.assertEqual(0, code)
        self.assertIn("nothing to commit", output)
        self.assertIn("already ready", output)
        self.assertEqual(before, self.git("rev-parse", "HEAD"))

    def test_review_commits_the_records_the_execution_wrote(self):
        self.run_command("task", "ready", "T001")
        directory = self.store / "tasks" / "T001-slug"
        (directory / "40-log.md").write_text("the log\n",
                                             encoding="utf-8")
        (directory / "50-result.md").write_text("the result\n",
                                                encoding="utf-8")

        code, output, _ = self.run_command("task", "review", "T001")

        self.assertEqual(0, code)
        self.assertIn("T001: ready -> review", output)
        self.assertIn("tasks/T001-slug/40-log.md", self.committed())
        self.assertIn("tasks/T001-slug/50-result.md", self.committed())
        self.assertEqual("", self.git("status", "--porcelain"))

    def test_it_prints_the_git_command_it_runs(self):
        """These write a repository the maintainer is not standing in,
        and a tool that edits somebody else's checkout without saying so
        is one nobody can check."""
        _, output, _ = self.run_command("task", "ready", "T001")

        self.assertIn("git -C doc/roadmap commit --", output)
        # The pathspec belongs to the command's own -C directory. Named
        # from this repository it would be a line that cannot be pasted.
        printed = [line for line in output.splitlines()
                   if "commit --" in line][0]
        self.assertIn(" tasks/", printed)
        self.assertNotIn("doc/roadmap/tasks", printed)

    def test_a_move_names_both_sides_so_the_old_path_is_not_left(self):
        """A commit naming only the destination leaves the deletion
        behind, and the task is then in two tiers at once — which is
        what ``task check`` reports as an id two directories claim."""
        self.run_command("task", "ready", "T001")

        self.assertFalse(
            (self.store / "tasks" / BACKLOG_TIER / "T001-slug").exists())
        self.assertNotIn(f"{BACKLOG_TIER}/T001-slug",
                         self.git("ls-files", "--",
                                  self.in_store("tasks")))

    def test_creating_a_task_commits_it(self):
        """The store is one repository every worktree reads, so a task
        nobody has committed is a task the next agent cannot see."""
        shutil.copy(PROJECT / "doc" / "roadmap" / "schema.yml",
                    self.store / "schema.yml")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "the schema")

        code, output, _ = self.run_command(
            "task", "new", "--type", "T", "--slug", "a-new-task",
            "--title", "A new task")

        self.assertEqual(0, code)
        self.assertIn("committed", output)
        self.assertEqual("", self.git("status", "--porcelain"))


class AcceptCommandTest(unittest.TestCase):
    """The command itself, from argv through to the store's commit.

    ``perform`` is covered above against a repository of its own, and
    passed throughout a period when ``task accept`` could not run at
    all: the module defined ``_transition`` twice, so the call meant for
    the transition reached a formatter of the same name and every
    invocation raised ``TypeError``. Nothing between argv and ``perform``
    was driven by a test. This is that stretch.
    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        configuration = self.root / ".cairn"
        configuration.mkdir()
        (configuration / "roady.yml").write_text(
            "store: doc/roadmap\n", encoding="utf-8")
        self.roadmap_root = self.root / "doc" / "roadmap"
        self.roadmap_root.mkdir(parents=True)
        write_task(self.roadmap_root, "T001", ACCEPTS_FROM)
        self.git("init", "--quiet")
        self.commit("the task as it was")
        self.git("branch", "-m", MAIN_BRANCH)
        self.git("checkout", "--quiet", "-b", "feat/T001-slug")
        (self.root / "work.txt").write_text("done\n", encoding="utf-8")
        self.commit("feat(meta): the work\n\nCloses T001")
        self.work_commit = self.git("rev-parse", "--short=7", "HEAD")

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", message)

    def accept(self, *argv) -> tuple[int, str, str]:
        """The real entry point, run from inside the repository."""
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(self.root)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(["task", "accept", "T001", *argv])
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def test_accepting_a_reviewed_task_runs_and_commits_the_store(self):
        code, output, errors = self.accept()

        self.assertEqual(0, code, msg=errors)
        self.assertIn("accept T001", self.git("log", "-1", "--format=%B"))
        meta = (self.roadmap_root / "tasks" / ARCHIVE_TIER / "T001-slug"
                / "00-meta.yml").read_text(encoding="utf-8")
        self.assertIn("status: done", meta)
        self.assertIn("committed", output)

    def test_the_work_is_recorded_without_being_named(self):
        """The tip is on the line the command already prints, so asking
        for it again made the maintainer copy a hash off their own
        screen."""
        self.accept()

        self.assertIn(f"Work: {self.root.name}@{self.work_commit}",
                      self.git("log", "-1", "--format=%B"))

    def test_naming_the_commits_replaces_the_default_entirely(self):
        """A change spanning two repositories names both, and a caller
        that says which commits did the work is not half-guessing."""
        self.accept("--sha", "one@aaaaaaa", "--sha", "two@bbbbbbb")
        message = self.git("log", "-1", "--format=%B")

        self.assertIn("Work: one@aaaaaaa, two@bbbbbbb", message)
        self.assertNotIn(self.work_commit, message)

    def test_a_task_that_is_not_in_review_is_refused_and_writes_nothing(
            self):
        meta = (self.roadmap_root / "tasks" / WORKING_SET_TIER
                / "T001-slug" / "00-meta.yml")
        meta.write_text(
            meta.read_text(encoding="utf-8")
            .replace(f"status: {ACCEPTS_FROM}", "status: ready"),
            encoding="utf-8")
        self.commit("chore(meta): back to ready")
        before = self.git("rev-parse", "HEAD")

        code, output, errors = self.accept()

        self.assertEqual(EXIT_REFUSED, code)
        self.assertIn(f"not {ACCEPTS_FROM}", errors)
        self.assertEqual(before, self.git("rev-parse", "HEAD"))
        self.assertEqual("", output)


class FromInsideTheStoreTest(unittest.TestCase):
    """A store beside its repository, and a command run in it.

    This is where an agent actually stands: `task path` sends it into
    the task directory, and the skills tell it to edit the files there.
    The board's questions answer; the two that read a working tree
    refuse rather than borrow one.
    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        parent = Path(directory.name).resolve()
        self.root = parent / "checkout"
        self.store = parent / "roadmap"
        (self.root / ".cairn").mkdir(parents=True)
        (self.root / ".cairn" / "roady.yml").write_text(
            "store: ../roadmap\n", encoding="utf-8")
        (self.store / ".cairn").mkdir(parents=True)
        (self.store / ".cairn" / "roady.yml").write_text(
            "identity:\n  name: board\n  email: board@example.com\n",
            encoding="utf-8")
        write_task(self.store, "T001", ACCEPTS_FROM)
        write_milestone(self.store, "v1", "  - T001")
        self.git(self.store, "init", "--quiet")
        self.commit(self.store, "the task as it was")
        self.git(self.root, "init", "--quiet")
        (self.root / "work.txt").write_text("done\n", encoding="utf-8")
        self.commit(self.root, "chore(meta): the tree")

    def git(self, where: Path, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(where), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def commit(self, where: Path, message: str) -> None:
        self.git(where, "add", "-A")
        self.git(where, "commit", "--quiet", "-m", message)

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

    def both(self, *argv) -> tuple[str, str]:
        """The same command from the checkout and from the store."""
        _, from_checkout, _ = self.run_in(self.root, *argv)
        _, from_store, _ = self.run_in(self.store, *argv)
        return from_checkout, from_store

    def test_task_path_answers_the_same_from_both(self):
        from_checkout, from_store = self.both("task", "path", "T001")

        self.assertEqual(from_checkout, from_store)
        self.assertTrue(Path(from_store.strip()).is_dir())

    def test_the_board_answers_the_same_from_both(self):
        for argv in (("roadmap", "status"), ("roadmap", "store"),
                     ("task", "touching", "work.txt", "--json"),
                     ("task", "deriving", "P001", "--json")):
            with self.subTest(command=" ".join(argv)):
                from_checkout, from_store = self.both(*argv)

                self.assertEqual(from_checkout, from_store)

    def test_the_overview_lands_in_the_store_it_was_run_from(self):
        """B023: the duplicate search greps a relative gen/tasks.csv,
        which used to resolve against a checkout that has no gen/."""
        code, output, errors = self.run_in(self.store, "roadmap",
                                           "overview")

        self.assertEqual(0, code, errors)
        written = self.store / "gen" / "tasks.csv"
        self.assertTrue(written.is_file(), output)
        self.assertIn("T001", written.read_text(encoding="utf-8"))

    def test_a_transition_commits_the_store_from_inside_it(self):
        """The command a task skill ends in, run where the skill left
        the agent standing."""
        code, output, errors = self.run_in(self.store, "task", "ready",
                                           "T001")

        self.assertEqual(0, code, errors)
        self.assertIn("status: ready", (
            self.store / "tasks" / WORKING_SET_TIER / "T001-slug"
            / "00-meta.yml").read_text(encoding="utf-8"))

    def test_it_commits_under_the_identity_the_store_declares(self):
        self.run_in(self.store, "task", "ready", "T001")

        self.assertEqual("board",
                         self.git(self.store, "log", "-1", "--format=%an"))

    def test_check_answers_a_clean_board_from_the_store(self):
        code, output, errors = self.run_in(self.store, "task", "check")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual("no findings\n", output)

    def test_check_reports_a_misplaced_task_from_the_store(self):
        write_task(self.store, "T002", "done")

        code, output, errors = self.run_in(self.store, "task", "check")

        self.assertEqual(EXIT_FINDINGS, code, errors)
        self.assertIn("T002-slug: done, belongs in", output)

    def test_check_from_the_store_says_the_path_scan_did_not_run(self):
        _, _, errors = self.run_in(self.store, "task", "check")

        self.assertIn("path references not scanned", errors)
        self.assertIn("is a store", errors)

    def test_check_names_the_store_it_read_from_both_places(self):
        for where in (self.root, self.store):
            with self.subTest(where=where.name):
                _, output, errors = self.run_in(where, "task", "check")

                self.assertEqual(f"store: {self.store}",
                                 errors.splitlines()[0])
                self.assertEqual("no findings\n", output)

    def test_installing_the_hook_still_refuses_in_the_store(self):
        code, output, errors = self.run_in(self.store, "task", "check",
                                           "--install-hook")

        self.assertEqual(EXIT_ERROR, code)
        self.assertIn("'task check --install-hook' configures a working "
                      "tree's git", errors)
        self.assertEqual("", output)

    def test_accept_refuses_and_says_which_tree_it_needed(self):
        code, output, errors = self.run_in(self.store, "task", "accept",
                                           "T001")

        self.assertEqual(EXIT_ERROR, code)
        self.assertIn("working tree", errors)
        self.assertEqual("", output)

    def test_the_refusal_does_not_name_a_checkout_to_use_instead(self):
        """A project is worked by several worktrees; naming one would be
        naming somebody else's."""
        _, _, errors = self.run_in(self.store, "task", "accept", "T001")

        self.assertNotIn(str(self.root), errors)

    def test_check_still_works_from_the_checkout(self):
        code, _, errors = self.run_in(self.root, "task", "check")

        self.assertEqual(EXIT_OK, code, errors)


class CheckByIdTest(unittest.TestCase):
    """`task check <ID>...`: the findings about those tasks, alone.

    T001 is finished and still in the working set; T002 is where it
    belongs. The board has one finding, and it is T001's.
    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        (self.root / ".cairn").mkdir()
        (self.root / ".cairn" / "roady.yml").write_text(
            "store: doc/roadmap\n", encoding="utf-8")
        store = self.root / "doc" / "roadmap"
        write_task(store, "T001", "done")
        write_task(store, "T002", "ready")
        write_milestone(store, "v1", "  - T001", "  - T002")
        subprocess.run(["git", "-C", str(self.root), "init", "--quiet"],
                       check=True)

    def check(self, *task_ids: str) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(self.root)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(["task", "check", *task_ids])
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def test_naming_the_task_with_a_finding_reports_it(self):
        code, output, errors = self.check("t001")

        self.assertEqual(EXIT_FINDINGS, code, errors)
        self.assertEqual(1, len(output.splitlines()))
        self.assertIn("T001-slug: done", output)

    def test_another_task_s_finding_alone_exits_zero(self):
        code, output, errors = self.check("T002")

        self.assertEqual(EXIT_OK, code, errors)
        self.assertEqual("no findings\n", output)

    def test_naming_no_task_reports_the_whole_board(self):
        code, output, _ = self.check()

        self.assertEqual(EXIT_FINDINGS, code)
        self.assertIn("T001-slug: done", output)

    def test_an_id_the_store_does_not_hold_fails_and_names_it(self):
        code, output, errors = self.check("T002", "T999")

        self.assertEqual(EXIT_ERROR, code)
        self.assertIn("T999", errors)
        self.assertEqual("", output)

    def test_installing_the_hook_with_an_id_is_refused(self):
        code, output, errors = self.check("T001", "--install-hook")

        self.assertEqual(EXIT_ERROR, code)
        self.assertIn("--install-hook", errors)
        self.assertIn("T001", errors)
        self.assertEqual("", output)


class RepositoryNameTest(unittest.TestCase):
    """Which repository a commit is recorded against."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.repository = self.root / "keepclone"
        self.repository.mkdir()
        self.git("init", "--quiet")
        (self.repository / "file.txt").write_text("x", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "base")

    def git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(self.repository), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def test_the_working_tree_is_named_by_its_repository(self):
        self.assertEqual("keepclone", repository_name(self.repository))

    def test_a_linked_worktree_reports_the_repository_not_itself(self):
        """Several checkouts of one repository share one history, so
        ``agent1@abc1234`` would name where a commit happened to be made
        rather than where it lives."""
        worktree = self.root / "agent1"
        self.git("worktree", "add", "--quiet", str(worktree), "-b",
                 "agent1")

        self.assertEqual("keepclone", repository_name(worktree))


class LandingCommandTest(unittest.TestCase):
    """Accepting as it is actually run: a sibling store, and a worktree.

    The other acceptance tests keep the board inside the repository
    being worked, which is the arrangement that hides everything
    interesting here — the merge has a worktree to run in, the store
    commit is in another repository entirely, and the worktree has a
    branch of its own to go back to.
    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.work = self.home / "keepclone"
        self.store = self.home / "store"
        self.worktree = self.home / "agent1"
        self._make_store()
        self._make_work()

    def git(self, root: Path, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def _make_store(self) -> None:
        self.store.mkdir()
        write_task(self.store, "T001", ACCEPTS_FROM)
        self.git(self.store, "init", "--quiet")
        self.git(self.store, "add", "-A")
        self.git(self.store, "commit", "--quiet", "-m", "the task")

    def _make_work(self) -> None:
        self.work.mkdir()
        (self.work / ".cairn").mkdir()
        (self.work / ".cairn" / "roady.yml").write_text(
            f"store: {self.store}\n", encoding="utf-8")
        (self.work / "f.txt").write_text("a\n", encoding="utf-8")
        self.git(self.work, "init", "--quiet")
        self.git(self.work, "add", "-A")
        self.git(self.work, "commit", "--quiet", "-m", "base")
        self.git(self.work, "branch", "-m", MAIN_BRANCH)
        # The worktree, on a branch named after it, with the task's
        # branch cut from main inside it -- what task-execute leaves.
        self.git(self.work, "worktree", "add", "--quiet",
                 str(self.worktree), "-b", "agent1")
        self.git(self.worktree, "switch", "--quiet", "-c",
                 "fix/T001-slug", MAIN_BRANCH)
        (self.worktree / "g.txt").write_text("b\n", encoding="utf-8")
        self.git(self.worktree, "add", "-A")
        self.git(self.worktree, "commit", "--quiet", "-m",
                 "fix(meta): the work\n\nCloses T001")

    def accept(self, *argv) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        here = os.getcwd()
        os.chdir(self.worktree)
        try:
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(["task", "accept", "T001", *argv])
        finally:
            os.chdir(here)
        return code, output.getvalue(), errors.getvalue()

    def branches(self) -> str:
        return self.git(self.work, "branch", "--format=%(refname:short)")

    def test_it_merges_records_and_tidies_up(self):
        tip = self.git(self.worktree, "rev-parse", "HEAD")

        code, output, errors = self.accept()

        self.assertEqual(EXIT_OK, code, msg=errors)
        # merged, and main really moved
        self.assertEqual(tip, self.git(self.work, "rev-parse",
                                       MAIN_BRANCH))
        # recorded, in the other repository
        self.assertIn("accept T001",
                      self.git(self.store, "log", "-1", "--format=%B"))
        self.assertEqual("status: done", (
            self.store / "tasks" / ARCHIVE_TIER / "T001-slug"
            / "00-meta.yml").read_text(encoding="utf-8")
            .splitlines()[2])
        # and put back where the maintainer left it
        self.assertEqual("agent1", self.git(self.worktree, "rev-parse",
                                            "--abbrev-ref", "HEAD"))
        self.assertEqual(tip, self.git(self.worktree, "rev-parse",
                                       "HEAD"))
        self.assertNotIn("fix/T001-slug", self.branches())
        self.assertIn("agent1 is now level with main", output)

    def test_it_names_every_git_command_it_runs(self):
        _, output, _ = self.accept()

        self.assertIn(f"git -C {self.work} merge --ff-only "
                      f"fix/T001-slug", output)
        self.assertIn(f"git -C {self.store} commit --", output)
        # Resolved: a store is named relative to the repository it
        # serves, and "…/agent1/../store" reads as a mistake.
        self.assertNotIn("/..", output)
        self.assertIn(f"git -C {self.worktree} switch agent1", output)
        self.assertIn(f"git -C {self.worktree} branch --delete "
                      f"fix/T001-slug", output)

    def test_a_dry_run_names_them_and_runs_none(self):
        tip = self.git(self.work, "rev-parse", MAIN_BRANCH)

        code, output, _ = self.accept("--dry-run")

        self.assertEqual(EXIT_OK, code)
        self.assertIn("merge --ff-only fix/T001-slug", output)
        self.assertEqual(tip, self.git(self.work, "rev-parse",
                                       MAIN_BRANCH))
        self.assertIn("fix/T001-slug", self.branches())

    def test_a_branch_behind_main_is_refused_before_anything_moves(self):
        self.git(self.work, "switch", "--quiet", MAIN_BRANCH)
        (self.work / "h.txt").write_text("c\n", encoding="utf-8")
        self.git(self.work, "add", "-A")
        self.git(self.work, "commit", "--quiet", "-m", "main moved on")
        before = self.git(self.work, "rev-parse", MAIN_BRANCH)

        code, output, errors = self.accept()

        self.assertEqual(EXIT_REFUSED, code)
        self.assertIn(f"behind {MAIN_BRANCH}", errors)
        self.assertIn(f"git rebase {MAIN_BRANCH}", errors)
        self.assertEqual(before, self.git(self.work, "rev-parse",
                                          MAIN_BRANCH))
        self.assertEqual("", output)

    def test_a_home_branch_with_its_own_work_is_refused(self):
        """Putting the worktree back would be a merge or a rebase, and
        a tool that stops halfway through one has left a working tree
        nobody asked for."""
        self.git(self.worktree, "switch", "--quiet", "agent1")
        (self.worktree / "stray.txt").write_text("x\n", encoding="utf-8")
        self.git(self.worktree, "add", "-A")
        self.git(self.worktree, "commit", "--quiet", "-m", "stray")
        self.git(self.worktree, "switch", "--quiet", "fix/T001-slug")

        code, _, errors = self.accept()

        self.assertEqual(EXIT_REFUSED, code)
        self.assertIn("would not fast-forward", errors)
        self.assertIn("fix/T001-slug", self.branches())


class ReportAcceptanceTest(unittest.TestCase):
    """What the command says, and on which stream it says it."""

    def report(self, function, *arguments):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            answer = function(*arguments)
        return answer, output.getvalue(), errors.getvalue()

    def transition(self, dry_run=False, **state):
        acceptance = plan(REVIEWED, replace(ON_A_BRANCH, **state))
        _, output, errors = self.report(
            report_transition, HERE, acceptance, dry_run)
        return output, errors

    def test_it_names_the_transition_the_tip_and_the_move(self):
        output, _ = self.transition()

        first, second, third, fourth = output.strip().splitlines()
        self.assertEqual("T001: review -> done", first)
        self.assertIn("1 commit ahead of main; the tip is", second)
        self.assertIn("2cce4b5 \"feat(meta): the work\"", second)
        self.assertIn(f"-> {TASKS_PREFIX}/{ARCHIVE_TIER}/T001-slug",
                      third)
        self.assertIn("committing that in", fourth)
        self.assertIn("as roady", fourth)

    def test_a_dry_run_says_what_it_would_have_done(self):
        output, _ = self.transition(dry_run=True)

        self.assertIn("would commit that in", output)
        self.assertNotIn("committing", output)

    def test_the_work_it_records_is_named_before_it_is_written(self):
        acceptance = plan(REVIEWED, ON_A_BRANCH)
        _, output, _ = self.report(report_transition, HERE, acceptance,
                                   False, ("keepclone@abc1234",))

        self.assertIn("recording keepclone@abc1234", output)

    def test_nothing_is_said_about_a_flag_that_is_no_longer_needed(self):
        """The work used to be recorded only when it was named, so a
        report with none warned. It is now taken from the branch the
        report is about, and a warning about ``--sha`` would be advice
        to type what the command already knows."""
        _, errors = self.transition()

        self.assertNotIn("--sha", errors)

    def test_a_branch_naming_no_task_warns_and_says_nothing_on_stdout(self):
        quiet = Commit(hash="d" * 40, message="feat(meta): no footer")

        output, errors = self.transition(commits=(quiet,))

        self.assertIn("Closes T001", errors)
        self.assertIn("right branch", errors)
        self.assertNotIn("Closes", output)

    def test_the_footer_it_finds_is_not_worth_a_line(self):
        _, errors = self.transition()

        self.assertNotIn("Closes T001", errors)

    def test_a_landing_that_finished_names_the_commit_and_the_branch(
            self):
        landed = Landed(ran=("git …",), committed="9f21ab0c4d",
                        remaining=(), failure=None)

        code, output, errors = self.report(
            report_landing, HERE, IN_A_WORKTREE, landed)

        first, second = output.strip().splitlines()
        self.assertIn("committed 9f21ab0", first)
        self.assertEqual(f"agent1 is now level with {MAIN_BRANCH}",
                         second)
        self.assertEqual("", errors)
        self.assertEqual(EXIT_OK, code)

    def test_a_landing_that_stopped_says_what_is_left_on_stderr(self):
        """Two repositories and no transaction between them, so a
        partial landing is a real state and is reported as the commands
        that finish it."""
        landed = Landed(ran=("git merge …",), committed=None,
                        remaining=("git -C /store commit -- tasks/x",),
                        failure="a hook refused the commit")

        code, output, errors = self.report(
            report_landing, HERE, IN_A_WORKTREE, landed)

        self.assertEqual(EXIT_ERROR, code)
        self.assertIn("a hook refused the commit", errors)
        self.assertIn("what is left to do:", errors)
        self.assertIn("git -C /store commit -- tasks/x", errors)
        self.assertEqual("", output)

    def test_a_refusal_is_an_answer_rather_than_a_failure(self):
        code, output, errors = self.report(
            report_refusals, [Refusal("T001 is ready, not review")])

        self.assertEqual(EXIT_REFUSED, code)
        self.assertEqual("", output)
        self.assertEqual("T001 is ready, not review", errors.strip())

    def test_what_makes_the_tree_unclean_is_listed_under_the_reason(self):
        refusal = Refusal("the working tree holds uncommitted changes",
                          (" M frontend/lib/app.dart", "?? scratch.txt"))

        _, _, errors = self.report(report_refusals, [refusal])

        self.assertEqual(3, len(errors.strip().splitlines()))
        self.assertIn("  ?? scratch.txt", errors)


class TaskIdTest(unittest.TestCase):
    """What an id is, read back off the text that carries it."""

    def test_an_id_splits_into_its_kind_and_its_number(self):
        self.assertEqual(("F", 73), parse_id("F073"))

    def test_the_padding_is_dropped_so_numbers_compare(self):
        self.assertEqual(("F", 1000), parse_id("F1000"))

    def test_something_that_is_not_an_id_is_not_read_as_one(self):
        for text in ("backlog", "f073", "F", "F073-slug", ""):
            with self.subTest(text=text):
                self.assertIsNone(parse_id(text))

    def test_a_number_is_written_three_digits_wide(self):
        self.assertEqual("F073", format_id("F", 73))

    def test_past_the_third_digit_the_format_widens(self):
        self.assertEqual("F1000", format_id("F", 1000))

    def test_a_task_directory_name_claims_the_id_it_starts_with(self):
        self.assertEqual("F073", task_id_in("F073-allocate-ids"))

    def test_a_tier_directory_claims_nothing(self):
        for name in (BACKLOG_TIER, ARCHIVE_TIER, "doc", "roadmap"):
            with self.subTest(name=name):
                self.assertIsNone(task_id_in(name))

    def test_a_slug_is_lower_case_words_joined_by_single_hyphens(self):
        self.assertTrue(is_slug("allocate-ids-across-branches"))
        self.assertTrue(is_slug("v2"))

    def test_anything_a_directory_could_not_be_named_is_not_a_slug(self):
        for text in ("Not A Slug", "two words", "trailing-", "--double",
                     "", "under_score"):
            with self.subTest(text=text):
                self.assertFalse(is_slug(text))


def claimed(task_id: str, name: str = "", source: str = "a-worktree",
            kind: str = WORKING_TREE) -> Claim:
    """One claim, named for the id unless the caller cares otherwise."""
    return Claim(task_id=task_id, name=name or f"{task_id}-slug",
                 source=source, kind=kind)


class NextFreeIdTest(unittest.TestCase):
    """The allocation rule, over a list of claims and no git at all."""

    def test_the_next_id_is_one_past_the_highest(self):
        claims = [claimed("F071"), claimed("F072")]

        self.assertEqual("F073", next_free(claims, "F"))

    def test_a_gap_is_left_alone_because_an_id_is_identity(self):
        """Re-using F050 would make one id mean two tasks in the log."""
        claims = [claimed("F049"), claimed("F051")]

        self.assertEqual("F052", next_free(claims, "F"))

    def test_a_kind_nothing_has_claimed_starts_at_one(self):
        self.assertEqual("U001", next_free([claimed("F072")], "U"))

    def test_no_claims_at_all_start_at_one(self):
        self.assertEqual("B001", next_free([], "B"))

    def test_another_kind_s_numbers_are_not_this_kind_s(self):
        claims = [claimed("T021"), claimed("B018")]

        self.assertEqual("F001", next_free(claims, "F"))

    def test_a_remote_ref_can_raise_the_next_id(self):
        """Over-returning is safe; under-returning is the collision."""
        claims = [claimed("F072"),
                  claimed("F080", source="refs/remotes/origin/main",
                          kind=REMOTE)]

        self.assertEqual("F081", next_free(claims, "F"))


class ConflictTest(unittest.TestCase):
    """The duplicate rule, over a list of claims and no git at all."""

    def test_one_id_under_two_names_is_a_conflict(self):
        claims = [claimed("F073", name="F073-alpha"),
                  claimed("F073", name="F073-beta", source="elsewhere",
                          kind=BRANCH)]

        found = conflicts(claims)

        self.assertEqual(1, len(found))
        self.assertEqual("F073", found[0].task_id)
        self.assertEqual(("F073-alpha", "F073-beta"),
                         tuple(claim.name for claim in found[0].claims))

    def test_one_task_found_in_three_sources_is_not_a_conflict(self):
        """The normal case: a committed task is in its branch and its
        working tree, and in every branch merged from it."""
        claims = [claimed("F072", source="one"),
                  claimed("F072", source="two", kind=BRANCH),
                  claimed("F072", source="three", kind=BRANCH)]

        self.assertEqual((), conflicts(claims))

    def test_a_name_carried_by_every_source_is_named_once(self):
        """Otherwise the odd directory out is buried in a line listing
        the same committed task eight times."""
        claims = [claimed("F073", name="F073-everywhere", source="one"),
                  claimed("F073", name="F073-everywhere", source="two"),
                  claimed("F073", name="F073-everywhere", kind=BRANCH,
                          source="refs/heads/three"),
                  claimed("F073", name="F073-the-odd-one", source="two")]

        found = conflicts(claims)

        self.assertEqual(("F073-everywhere", "F073-the-odd-one"),
                         tuple(claim.name for claim in found[0].claims))
        self.assertEqual("one", found[0].claims[0].source)

    def test_the_source_named_is_one_the_directory_can_be_renamed_in(self):
        """A branch nobody holds has to be checked out before a rename;
        a working tree carrying the same name does not."""
        claims = [claimed("F073", name="F073-alpha", source="a-worktree"),
                  claimed("F073", name="F073-beta", kind=BRANCH,
                          source="refs/heads/elsewhere"),
                  claimed("F073", name="F073-beta",
                          source="another-worktree")]

        found = conflicts(claims)

        self.assertEqual([WORKING_TREE, WORKING_TREE],
                         [claim.kind for claim in found[0].claims])
        self.assertEqual("another-worktree", found[0].claims[1].source)

    def test_a_name_only_a_branch_holds_names_that_branch(self):
        claims = [claimed("F073", name="F073-alpha", source="a-worktree"),
                  claimed("F073", name="F073-beta", kind=BRANCH,
                          source="refs/heads/elsewhere")]

        found = conflicts(claims)

        self.assertEqual("refs/heads/elsewhere",
                         found[0].claims[1].source)

    def test_a_pair_nobody_here_can_rename_is_not_reported(self):
        claims = [claimed("F073", name="F073-alpha", kind=REMOTE,
                          source="refs/remotes/origin/main"),
                  claimed("F073", name="F073-beta", kind=REMOTE,
                          source="refs/remotes/other/main")]

        self.assertEqual((), conflicts(claims))

    def test_a_remote_name_never_conflicts_with_a_local_one(self):
        claims = [claimed("F073", name="F073-alpha"),
                  claimed("F073", name="F073-beta", kind=REMOTE,
                          source="refs/remotes/origin/main")]

        self.assertEqual((), conflicts(claims))

    def test_conflicts_come_back_in_id_order(self):
        claims = [claimed("F100", name="F100-a"),
                  claimed("F100", name="F100-b", kind=BRANCH),
                  claimed("F073", name="F073-a"),
                  claimed("F073", name="F073-b", kind=BRANCH)]

        found = conflicts(claims)

        self.assertEqual(["F073", "F100"],
                         [conflict.task_id for conflict in found])


class SweepTest(unittest.TestCase):
    """The reader, against a repository and worktrees of its own.

    Never against this one: the sweep reads every working tree the
    maintainer has open, and a test that wrote into one of them would
    reach work in progress.
    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.parent = Path(directory.name)
        self.root = self.parent / "first-tree"
        self.root.mkdir()
        self.git("init", "--quiet")
        self.claim(self.root, "F001-first")
        self.commit("the first task")
        self.git("branch", "-m", MAIN_BRANCH)

    def git(self, *arguments: str, root: Path | None = None) -> str:
        completed = subprocess.run(
            ["git", "-C", str(root or self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def commit(self, message: str, root: Path | None = None) -> None:
        self.git("add", "-A", root=root)
        self.git("commit", "--quiet", "-m", message, root=root)

    def claim(self, tree: Path, name: str) -> Path:
        """A task directory, with the one file that makes it committable."""
        directory = tree / TASKS_PREFIX / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "00-meta.yml").write_text("id: x\n", encoding="utf-8")
        return directory

    def add_worktree(self, name: str, *arguments: str) -> Path:
        tree = self.parent / name
        self.git("worktree", "add", "--quiet", str(tree), *arguments)
        return tree

    def swept(self) -> Sweep:
        return sweep(self.root, TASKS_PREFIX)

    def claims_from(self, source: str) -> tuple[str, ...]:
        return tuple(claim.name for claim in self.swept().claims
                     if claim.source == source)

    def test_a_task_created_and_not_yet_committed_is_still_found(self):
        """The collision this exists for: it is in no ref at all."""
        second = self.add_worktree("second-tree", "-b", "second")
        self.claim(second, "F002-uncommitted")

        self.assertIn("F002-uncommitted",
                      self.claims_from("second-tree"))

    def test_a_checked_out_branch_is_read_from_its_working_tree(self):
        """So that renaming a directory clears the finding it caused,
        rather than being reported against the last commit until the
        commit the finding blocks is made."""
        second = self.add_worktree("second-tree", "-b", "second")
        self.claim(second, "F002-before")
        self.commit("a task to rename", root=second)
        (second / TASKS_PREFIX / "F002-before").rename(
            second / TASKS_PREFIX / "F002-after")

        names = self.claims_from("second-tree")

        self.assertIn("F002-after", names)
        self.assertNotIn("F002-before", names)

    def test_a_branch_no_worktree_holds_is_read_from_its_commit(self):
        self.git("checkout", "--quiet", "-b", "unheld")
        self.claim(self.root, "F003-on-a-branch")
        self.commit("a task only that branch has")
        self.git("checkout", "--quiet", MAIN_BRANCH)

        self.assertIn("F003-on-a-branch",
                      self.claims_from("refs/heads/unheld"))

    def test_a_detached_worktree_contributes_its_files_and_no_ref(self):
        detached = self.add_worktree("loose-tree", "--detach", "HEAD")
        self.claim(detached, "F004-detached")

        swept = self.swept()

        self.assertIn("F004-detached", self.claims_from("loose-tree"))
        self.assertEqual([WORKING_TREE],
                         [source.kind for source in swept.sources
                          if source.name == "loose-tree"])

    def test_a_worktree_git_has_not_pruned_yet_is_skipped(self):
        second = self.add_worktree("second-tree", "-b", "second")
        self.claim(second, "F002-gone")
        self.commit("a task about to vanish", root=second)
        shutil.rmtree(second)

        swept = self.swept()

        self.assertEqual([], [source for source in swept.sources
                              if source.name == "second-tree"])
        self.assertIn("F002-gone",
                      self.claims_from("refs/heads/second"))

    def test_a_branch_whose_roadmap_has_no_tasks_claims_nothing(self):
        self.git("checkout", "--quiet", "--orphan", "empty")
        self.git("rm", "-r", "--quiet", "--cached", ".")
        shutil.rmtree(self.root / "doc")
        (self.root / "README.md").write_text("nothing\n", encoding="utf-8")
        self.commit("a branch from before the roadmap")
        self.git("checkout", "--quiet", MAIN_BRANCH)

        self.assertEqual((), self.claims_from("refs/heads/empty"))

    def test_every_working_tree_and_unheld_branch_is_a_source(self):
        self.add_worktree("second-tree", "-b", "second")
        self.git("branch", "unheld")

        swept = self.swept()

        self.assertEqual(2, swept.counted(WORKING_TREE))
        self.assertEqual(("refs/heads/unheld",),
                         tuple(source.name for source in swept.sources
                               if source.kind == BRANCH))

    def test_the_same_task_in_a_branch_and_its_worktree_is_one_id(self):
        self.add_worktree("second-tree", "-b", "second")

        swept = self.swept()

        self.assertEqual(("F001",), swept.claimed_ids)
        self.assertEqual((), conflicts(swept.claims))

    def test_one_id_claimed_by_two_worktrees_is_a_conflict(self):
        second = self.add_worktree("second-tree", "-b", "second")
        self.claim(self.root, "F002-alpha")
        self.claim(second, "F002-beta")

        found = conflicts(self.swept().claims)

        self.assertEqual(1, len(found))
        self.assertEqual("F002", found[0].task_id)
        self.assertEqual({"F002-alpha", "F002-beta"},
                         {claim.name for claim in found[0].claims})


class StoreSweepTest(unittest.TestCase):
    """Which repository the sweep asks, when the store is beside it.

    A store is usually a sibling repository with a git of its own, and
    the ids are claimed by *its* branches and working trees. Asking the
    worked repository's git about a path outside it is refused outright,
    so this is the layout that has to be exercised rather than assumed.
    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.parent = Path(directory.name).resolve()

    def repository(self, name: str) -> Path:
        root = self.parent / name
        root.mkdir()
        self.git(root, "init", "--quiet")
        self.git(root, "branch", "-m", MAIN_BRANCH)
        return root

    def git(self, root: Path, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def worked(self, root: Path, store: str) -> Path:
        """A repository roady can be run in, pointed at ``store``."""
        configuration = root / ".cairn"
        configuration.mkdir()
        (configuration / "roady.yml").write_text(
            f"store: {store}\n", encoding="utf-8")
        return root

    def claim(self, store: Path, name: str) -> None:
        directory = store / "tasks" / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "00-meta.yml").write_text("id: x\n",
                                               encoding="utf-8")

    def commit(self, root: Path, message: str) -> None:
        self.git(root, "add", "-A")
        self.git(root, "commit", "--quiet", "-m", message)

    def test_a_store_beside_the_repository_is_swept_from_its_own_git(self):
        """The failure this fixes: the worked repository's git was asked
        about a path outside it, and refused it outright.

        The worked repository carries a commit and a branch no working
        tree holds, because it is reading *those refs* that breaks: a
        repository with no ref never reaches the call that fails, and a
        ref its own worktree holds is read from the files instead.
        """
        store = self.repository("store")
        self.claim(store, "F001-first")
        self.commit(store, "the first task")
        root = self.worked(self.repository("worked"), "../store")
        self.commit(root, "the configuration")
        self.git(root, "branch", "unheld")

        swept = store_sweep(for_directory(root))

        self.assertEqual(("F001",), swept.claimed_ids)

    def test_a_store_inside_the_repository_is_swept_as_before(self):
        """The other layout, and the one every other test here uses."""
        root = self.worked(self.repository("worked"), "doc/roadmap")
        self.claim(root / "doc" / "roadmap", "F001-first")
        self.commit(root, "the first task")

        swept = store_sweep(for_directory(root))

        self.assertEqual(("F001",), swept.claimed_ids)

    def test_a_branch_of_the_store_claims_an_id_the_worked_tree_lacks(self):
        """The claim is the store's to make: nothing about the id is
        committed to the repository being worked on."""
        store = self.repository("store")
        self.claim(store, "F001-first")
        self.commit(store, "the first task")
        self.git(store, "checkout", "--quiet", "-b", "second")
        self.claim(store, "F002-second")
        self.commit(store, "a second task")
        self.git(store, "checkout", "--quiet", MAIN_BRANCH)
        root = self.worked(self.repository("worked"), "../store")

        swept = store_sweep(for_directory(root))

        self.assertEqual(("F001", "F002"), swept.claimed_ids)

    def test_a_store_in_no_repository_at_all_says_so(self):
        store = self.parent / "loose-store"
        (store / "tasks").mkdir(parents=True)
        root = self.worked(self.repository("worked"), "../loose-store")

        with self.assertRaises(RoadyError):
            store_sweep(for_directory(root))


class SchemaTest(unittest.TestCase):
    """The declaration a new task is written from, and its refusals."""

    def setUp(self):
        self.schema = load_schema(HERE.store)

    def test_the_kinds_are_the_ones_the_schema_declares(self):
        self.assertEqual(("F", "T", "B", "D", "U"),
                         id_prefixes(self.schema))

    def test_the_field_order_is_the_order_the_schema_declares_them(self):
        fields = meta_fields(self.schema)

        self.assertEqual(("id", "title", "status"),
                         fields.required[:3])
        self.assertIn("ICE", fields.required)

    def test_a_list_type_is_told_apart_from_every_other_type(self):
        fields = meta_fields(self.schema)

        self.assertTrue(fields.is_list("components"))
        self.assertTrue(fields.is_list("depends_on"))
        self.assertFalse(fields.is_list("abstract"))
        self.assertFalse(fields.is_list("impact"))

    def test_the_five_headings_come_from_the_schema(self):
        self.assertEqual(
            ("Abstract", "Context", "Goal", "Acceptance Criteria",
             "Evidence"),
            description_sections(self.schema))

    def test_a_key_the_schema_does_not_declare_names_itself(self):
        with self.assertRaises(RoadmapError) as raised:
            meta_fields({"task": {"required_files": {}}})

        self.assertIn("00-meta.yml", str(raised.exception))

    def test_a_missing_section_list_is_refused_rather_than_guessed(self):
        with self.assertRaises(RoadmapError) as raised:
            description_sections({"files": {}})

        self.assertIn("10-description.md", str(raised.exception))

    def test_ids_declaring_no_prefix_are_refused(self):
        with self.assertRaises(RoadmapError) as raised:
            id_prefixes({"ids": {"legacy": {"field": "legacy_id"}}})

        self.assertIn("prefix", str(raised.exception))

    def test_a_schema_that_is_not_a_mapping_is_refused(self):
        with self.assertRaises(RoadmapError):
            meta_fields({"task": {"required_files": {"00-meta.yml":
                                                     "markdown"}}})


class RenderNewTaskTest(unittest.TestCase):
    """The two files, rendered from the schema and nothing else."""

    def setUp(self):
        self.schema = load_schema(HERE.store)
        self.fields = meta_fields(self.schema)
        self.meta = render_meta(self.fields, "F073", "A new task",
                                "2026-08-17")

    def parsed(self) -> dict:
        return parse(self.meta)

    def test_the_fields_are_the_schema_s_order_plus_the_skeleton(self):
        self.assertEqual([*self.fields.required, *SKELETON_OPTIONAL],
                         list(self.parsed()))

    def test_the_skeleton_asks_only_for_fields_the_schema_declares(self):
        for field in SKELETON_OPTIONAL:
            with self.subTest(field=field):
                self.assertIn(field, self.fields.optional)

    def test_the_four_values_the_command_knows_are_set(self):
        """``created`` is written unquoted, so YAML gives back a date."""
        parsed = self.parsed()

        self.assertEqual({"id": "F073", "title": "A new task",
                          "status": NEW_STATUS, "created": "2026-08-17"},
                         {"id": parsed["id"], "title": parsed["title"],
                          "status": parsed["status"],
                          "created": str(parsed["created"])})

    def test_a_list_field_arrives_as_an_empty_list(self):
        self.assertEqual([], self.parsed()["components"])
        self.assertEqual([], self.parsed()["depends_on"])

    def test_every_other_field_arrives_empty_rather_than_scored(self):
        """A default score is indistinguishable from a judged one."""
        parsed = self.parsed()
        judged = ("epic", "milestone", "abstract", "impact",
                  "confidence", "ease", "ICE", "evidence_confidence",
                  "consistency", "ai_confidence",
                  "ai_confidence_reason")

        for field in judged:
            with self.subTest(field=field):
                self.assertIsNone(parsed[field])

    def test_a_title_carrying_a_quote_still_parses_back(self):
        meta = render_meta(self.fields, "F073",
                           'A "quoted" title: with a colon', "2026-08-17")

        self.assertEqual('A "quoted" title: with a colon',
                         parse(meta)["title"])

    def test_the_description_is_the_title_then_the_five_headings(self):
        sections = description_sections(self.schema)

        rendered = render_description("A new task", sections)

        self.assertEqual(["# A new task", "# Abstract", "# Context",
                          "# Goal", "# Acceptance Criteria",
                          "# Evidence"],
                         [line for line in rendered.splitlines() if line])

    def test_nothing_is_written_under_a_heading(self):
        rendered = render_description("A new task", ("Abstract",))

        self.assertEqual("# A new task\n\n# Abstract\n", rendered)


def one_source_sweep(*claims: Claim) -> Sweep:
    """A sweep of one working tree, for the parts that only need claims."""
    return Sweep(sources=(Source("a-worktree", WORKING_TREE),),
                 claims=claims)


class CreateTaskTest(unittest.TestCase):
    """The one write, against a roadmap directory of its own."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.schema = load_schema(HERE.store)

    def allocation(self, slug: str = "a-probe"):
        return allocate(one_source_sweep(claimed("F072")), self.schema,
                        "F", slug, "A probe", "2026-08-17")

    def test_the_task_lands_in_the_tier_its_status_implies(self):
        allocation = self.allocation()

        self.assertEqual(f"tasks/{BACKLOG_TIER}/F073-a-probe",
                         allocation.directory)

    def test_it_writes_the_directory_and_both_files(self):
        written = create(self.root, self.allocation(), HERE.root)

        directory = self.root / "tasks" / BACKLOG_TIER / "F073-a-probe"
        self.assertTrue((directory / "00-meta.yml").is_file())
        self.assertTrue((directory / "10-description.md").is_file())
        self.assertEqual(2, len(written))

    def test_the_task_it_wrote_loads_as_a_task(self):
        create(self.root, self.allocation(), HERE.root)

        roadmap = load_roadmap(self.root)

        self.assertEqual("F073", roadmap.task("F073").id)
        self.assertEqual(NEW_STATUS, roadmap.task("F073").status)

    def test_a_directory_that_is_already_there_is_refused(self):
        create(self.root, self.allocation(), HERE.root)

        with self.assertRaises(TaskError) as raised:
            create(self.root, self.allocation(), HERE.root)

        self.assertIn("already there", str(raised.exception))

    def test_deciding_the_allocation_writes_nothing(self):
        """What --dry-run rests on: only create touches disk."""
        self.allocation()

        self.assertEqual([], list(self.root.iterdir()))


class ReportAllocationTest(unittest.TestCase):
    """What the command says about an id, and what it rests on."""

    def setUp(self):
        self.schema = load_schema(HERE.store)

    def report(self, sweep_result: Sweep, dry_run: bool = False):
        allocation = allocate(sweep_result, self.schema, "F", "a-probe",
                              "A probe", "2026-08-17")
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            report_allocation(HERE, allocation, dry_run)
        return output.getvalue(), errors.getvalue()

    def full_sweep(self) -> Sweep:
        return Sweep(
            sources=(Source("first-tree", WORKING_TREE),
                     Source("second-tree", WORKING_TREE),
                     Source("refs/heads/unheld", BRANCH),
                     Source("refs/remotes/origin/main", REMOTE)),
            claims=(claimed("F072", source="first-tree"),
                    claimed("T021", source="first-tree")),
        )

    def test_it_names_the_id_and_what_the_id_was_chosen_against(self):
        output, _ = self.report(self.full_sweep())

        self.assertIn("F073: next free F;", output)
        self.assertIn("2 branches and 2 working trees claim 2 ids",
                      output)

    def test_one_source_of_a_kind_is_not_reported_as_several(self):
        output, _ = self.report(one_source_sweep(claimed("F072")))

        self.assertIn("0 branches and 1 working tree claim 1 id",
                      output)

    def test_it_names_both_files_and_what_is_left_to_fill_in(self):
        output, _ = self.report(self.full_sweep())

        meta, description = output.splitlines()[1:3]
        self.assertIn("00-meta.yml", meta)
        self.assertIn("13 fields empty", meta)
        self.assertIn("10-description.md", description)
        self.assertIn("5 sections", description)

    def test_it_says_where_the_empty_fields_are_explained(self):
        """By name and by the command that resolves it, never by a
        path: the skill ships with roady, so a path would be this
        installation's and wrong in the checkout reading the line."""
        output, _ = self.report(self.full_sweep())

        last = output.splitlines()[-1]
        self.assertIn("task-create", last)
        self.assertIn("roady skills path", last)

    def test_a_dry_run_says_it_would_create_and_names_no_next_step(self):
        output, _ = self.report(self.full_sweep(), dry_run=True)

        self.assertEqual(2, output.count("would create "))
        self.assertIn("--dry-run", output.splitlines()[-1])
        self.assertNotIn("task-create.md", output)


class NewCommandTest(unittest.TestCase):
    """The command line, on the paths that refuse or rehearse only.

    ``new`` takes no ``--roadmap``, following ``accept``, so a test that
    ran it for real would create a task in this repository.
    """

    def test_a_dry_run_prints_an_id_and_writes_nothing(self):
        before = uncommitted(HERE.root)

        code, output, _ = run_command(
            "task", "new", "--type", "F", "--slug", "a-probe",
            "--title", "A probe", "--dry-run")

        self.assertEqual(0, code)
        self.assertRegex(output, r"^F[0-9]{3}: next free F;")
        self.assertIn("would create ", output)
        self.assertEqual(before, uncommitted(HERE.root))

    def test_a_kind_the_schema_does_not_declare_is_refused(self):
        code, output, errors = run_command(
            "task", "new", "--type", "X", "--slug", "a", "--title", "A")

        self.assertEqual(1, code)
        self.assertEqual("", output)
        self.assertIn("not a task type", errors)

    def test_a_slug_a_directory_could_not_be_named_is_refused(self):
        code, output, errors = run_command(
            "task", "new", "--type", "F", "--slug", "Not A Slug",
            "--title", "A")

        self.assertEqual(1, code)
        self.assertEqual("", output)
        self.assertIn("not a slug", errors)

    def test_no_id_is_claimed_twice_in_this_repository(self):
        """The backstop the hook misses, as the other two checks are.

        A commit made with ``--no-verify``, or from a clone where the
        hook was never turned on, reaches the test suite anyway.
        """
        found = conflicts(sweep(HERE.root, TASKS_PREFIX).claims)

        self.assertEqual((), found, f"{len(found)} duplicate id(s)")


class ReportConflictTest(unittest.TestCase):
    """The third finding: an id two directories claim."""

    def report(self, *conflicts_found: Conflict):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = report_findings(HERE, (), (), conflicts_found)
        return code, output.getvalue(), errors.getvalue()

    def conflict(self) -> Conflict:
        return Conflict("F073", (
            claimed("F073", name="F073-alpha", source="keepclone-agent1"),
            claimed("F073", name="F073-beta", kind=BRANCH,
                    source="refs/heads/keepclone-agent2"),
        ))

    def test_it_leads_with_the_id_and_names_every_claimant(self):
        _, output, _ = self.report(self.conflict())

        self.assertEqual(
            "F073: claimed as F073-alpha (keepclone-agent1, working "
            "tree) and F073-beta (refs/heads/keepclone-agent2, branch)",
            output.strip())

    def test_a_duplicate_is_an_answer_rather_than_a_failure(self):
        code, _, _ = self.report(self.conflict())

        self.assertEqual(EXIT_FINDINGS, code)

    def test_what_to_do_about_it_stays_off_the_findings(self):
        _, output, errors = self.report(self.conflict())

        self.assertEqual(1, len(output.strip().splitlines()))
        self.assertIn("1 duplicate id.", errors)
        self.assertIn("task new", errors)

    def test_every_kind_of_finding_is_one_answer(self):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = report_findings(
                HERE, [Reference("lib/editor.dart", 552, "F048")],
                [MISPLACED_T001], [self.conflict()],
                [DISAGREEING_T006])

        self.assertEqual(EXIT_FINDINGS, code)
        self.assertEqual(4, len(output.getvalue().strip().splitlines()))
        self.assertEqual(4, len(errors.getvalue().strip().splitlines()))


class ReportDisagreementTest(unittest.TestCase):
    """The fourth finding: a task and a milestone that contradict."""

    def report(self, *found: Disagreement):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = report_findings(HERE, (), (), (), found)
        return code, output.getvalue(), errors.getvalue()

    def test_it_leads_with_the_id_and_says_which_file_is_behind(self):
        _, output, _ = self.report(DISAGREEING_T006)

        self.assertEqual("T006: names v1; v1 does not list it",
                         output.strip())

    def test_a_disagreement_is_an_answer_rather_than_a_failure(self):
        code, _, _ = self.report(DISAGREEING_T006)

        self.assertEqual(EXIT_FINDINGS, code)

    def test_what_to_do_about_it_stays_off_the_findings(self):
        _, output, errors = self.report(DISAGREEING_T006)

        self.assertEqual(1, len(output.strip().splitlines()))
        self.assertIn("1 milestone disagreement.", errors)
        self.assertIn("task place", errors)


class MilestoneListTest(unittest.TestCase):
    """The line edits, against literal YAML and no roadmap at all."""

    HEAD = ('id: v0\ntitle: "make the workflow carry the work"\n'
            'status: ready\ngoal: >-\n  a block scalar\n  over two '
            'lines\n')
    LIST = ("tasks:\n"
            "  # the daily toil, in the order it stops hurting\n"
            "  - F058\n"
            "  - T021\n"
            "  # parallel work\n"
            "  - F061\n")

    def setUp(self):
        self.text = self.HEAD + self.LIST

    def lines_of(self, text: str) -> list[str]:
        return text.splitlines()

    def test_it_reads_the_ids_in_the_order_the_list_holds_them(self):
        self.assertEqual(("F058", "T021", "F061"), entries(self.text))

    def test_after_puts_the_id_directly_below_its_anchor(self):
        placed = insert(self.text, "F063", Position(AFTER, "T021"))

        self.assertEqual(("F058", "T021", "F063", "F061"),
                         entries(placed))

    def test_before_puts_the_id_directly_above_its_anchor(self):
        placed = insert(self.text, "F063", Position(BEFORE, "T021"))

        self.assertEqual(("F058", "F063", "T021", "F061"),
                         entries(placed))

    def test_first_puts_it_at_the_head_of_the_order(self):
        placed = insert(self.text, "F063", Position(FIRST))

        self.assertEqual(("F063", "F058", "T021", "F061"),
                         entries(placed))

    def test_last_puts_it_at_the_end_of_the_order(self):
        placed = insert(self.text, "F063", Position(LAST))

        self.assertEqual(("F058", "T021", "F061", "F063"),
                         entries(placed))

    def test_a_section_comment_keeps_the_block_it_labels(self):
        """``--first`` lands under the leading comment, not above it.

        The comments are the record of why the order is what it is, so
        an insertion that detached one from its block would lose it.
        """
        placed = insert(self.text, "F063", Position(FIRST))

        self.assertEqual(
            ["tasks:",
             "  # the daily toil, in the order it stops hurting",
             "  - F063", "  - F058", "  - T021", "  # parallel work",
             "  - F061"],
            self.lines_of(placed)[len(self.lines_of(self.HEAD)):])

    def test_an_anchor_above_a_comment_lands_above_it_too(self):
        """The comment after T021 labels what comes next, not T021."""
        placed = insert(self.text, "F063", Position(AFTER, "T021"))

        self.assertIn("  - T021\n  - F063\n  # parallel work\n", placed)

    def test_the_rest_of_the_file_is_left_exactly_as_it_was(self):
        placed = insert(self.text, "F063", Position(LAST))

        self.assertEqual(self.text + "  - F063\n", placed)

    def test_the_new_entry_copies_the_indentation_it_is_anchored_to(self):
        text = "tasks:\n    - F058\n"

        placed = insert(text, "F063", Position(AFTER, "F058"))

        self.assertEqual("tasks:\n    - F058\n    - F063\n", placed)

    def test_an_empty_list_takes_the_id_as_its_first_entry(self):
        text = "id: v2\ntasks:\n"

        for position in (Position(FIRST), Position(LAST)):
            with self.subTest(position=position.kind):
                self.assertEqual("id: v2\ntasks:\n  - F063\n",
                                 insert(text, "F063", position))

    def test_a_key_after_the_list_is_not_mistaken_for_an_entry(self):
        text = "tasks:\nepics:\n  - E17\n"

        placed = insert(text, "F063", Position(LAST))

        self.assertEqual("tasks:\n  - F063\nepics:\n  - E17\n", placed)

    def test_an_anchor_the_list_does_not_carry_is_refused(self):
        with self.assertRaises(TaskError) as raised:
            insert(self.text, "F063", Position(AFTER, "F999"))

        self.assertIn("does not list F999", str(raised.exception))

    def test_an_anchor_is_refused_when_the_list_is_empty(self):
        with self.assertRaises(TaskError):
            insert("tasks:\n", "F063", Position(BEFORE, "F058"))

    def test_an_id_the_list_already_holds_is_refused(self):
        with self.assertRaises(TaskError) as raised:
            insert(self.text, "T021", Position(LAST))

        self.assertIn("already lists T021", str(raised.exception))

    def test_removing_an_id_takes_out_its_line_and_nothing_else(self):
        self.assertEqual(self.text.replace("  - T021\n", ""),
                         remove(self.text, "T021"))

    def test_removing_an_id_the_list_never_held_changes_nothing(self):
        self.assertEqual(self.text, remove(self.text, "F999"))

    def test_a_file_with_two_task_lists_is_refused(self):
        text = "tasks:\n  - F058\ntasks:\n  - T021\n"

        with self.assertRaises(TaskError) as raised:
            entries(text)

        self.assertIn("2 top-level 'tasks:' lines",
                      str(raised.exception))

    def test_a_file_with_no_task_list_is_refused(self):
        with self.assertRaises(TaskError) as raised:
            entries("id: v2\nstatus: backlog\n")

        self.assertIn("0 top-level 'tasks:' lines",
                      str(raised.exception))

    def test_an_indented_task_list_belongs_to_something_else(self):
        with self.assertRaises(TaskError):
            entries("release:\n  tasks:\n    - F058\n")

    def test_a_list_written_on_one_line_is_refused(self):
        with self.assertRaises(TaskError) as raised:
            insert("tasks: [F058, T021]\n", "F063", Position(LAST))

        self.assertIn("an entry per line", str(raised.exception))

    def test_a_comment_after_the_key_is_not_a_list_on_one_line(self):
        text = "tasks:  # in the order they run\n  - F058\n"

        self.assertEqual(("F058",), entries(text))


class SetFieldTest(unittest.TestCase):
    """Any one top-level field, and the text a write would leave."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.meta = Path(directory.name) / "00-meta.yml"
        self.meta.write_text(task_meta("T001"), encoding="utf-8")

    def read(self) -> str:
        return self.meta.read_text(encoding="utf-8")

    def test_it_writes_a_field_that_is_not_the_status(self):
        set_field(self.meta, "milestone", "v2")

        self.assertIn("milestone: v2\n", self.read())

    def test_it_returns_the_value_it_replaced(self):
        self.assertEqual("v1", set_field(self.meta, "milestone", "v2"))

    def test_every_other_line_is_left_exactly_as_it_was(self):
        before = self.read()

        set_field(self.meta, "milestone", "v2")

        self.assertEqual(before.replace("milestone: v1",
                                        "milestone: v2"), self.read())

    def test_a_cleared_field_keeps_no_trailing_space(self):
        set_field(self.meta, "milestone", EMPTY)

        self.assertIn("milestone:\n", self.read())
        self.assertNotIn("milestone: \n", self.read())

    def test_the_text_a_write_would_leave_is_not_written(self):
        before = self.read()

        edited = text_with_field(self.meta, "milestone", "v2")

        self.assertEqual(before, self.read())
        self.assertIn("milestone: v2\n", edited)

    def test_a_field_the_file_does_not_carry_is_refused(self):
        with self.assertRaises(TaskError) as raised:
            text_with_field(self.meta, "epic", "E17")

        self.assertIn("no top-level 'epic:' line", str(raised.exception))


class PlacementFixture(unittest.TestCase):
    """A roadmap of its own: two milestones, and five tasks in them."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        write_task(self.root, "F001", milestone="v1")
        write_task(self.root, "F002", milestone="v1")
        write_task(self.root, "F003", milestone="v2")
        write_task(self.root, "F004", milestone="v2")
        write_task(self.root, "F005", milestone=EMPTY)
        self.first = write_milestone(self.root, "v1",
                                     "  # the toil", "  - F001",
                                     "  - F002")
        self.second = write_milestone(self.root, "v2", "  - F003",
                                      "  - F004")

    def roadmap(self):
        return load_roadmap(self.root)

    def task(self, task_id: str) -> Task:
        return self.roadmap().task(task_id)

    def meta_of(self, task_id: str) -> Path:
        return self.root / self.task(task_id).path / "00-meta.yml"


class PlacementRefusalTest(PlacementFixture):
    """Every rule that is answered before a file is read."""

    def refuse(self, task_id: str, milestone=None, position=None):
        roadmap = self.roadmap()
        task = roadmap.task(task_id)
        return placement.refusals(roadmap, task, milestone, position)

    def test_a_milestone_and_a_position_have_nothing_to_refuse(self):
        self.assertEqual((), self.refuse("F001", "v2",
                                         Position(AFTER, "F003")))

    def test_a_position_alone_reorders_inside_the_milestone_named(self):
        self.assertEqual((), self.refuse("F001", None,
                                         Position(LAST)))

    def test_a_milestone_without_a_position_is_refused(self):
        refused = self.refuse("F001", "v2")

        self.assertEqual(1, len(refused))
        self.assertIn("no position given", refused[0].reason)
        self.assertEqual(("--after <ID>", "--before <ID>", "--first",
                          "--last"), refused[0].details)

    def test_a_task_naming_no_milestone_cannot_be_reordered(self):
        refused = self.refuse("F005", None, Position(LAST))

        self.assertEqual(1, len(refused))
        self.assertIn("would be in no milestone", refused[0].reason)

    def test_a_milestone_the_roadmap_does_not_have_is_refused(self):
        refused = self.refuse("F001", "v9", Position(LAST))

        self.assertIn("no milestone with id 'v9'", refused[0].reason)
        self.assertIn("v1, v2", refused[0].reason)

    def test_unplacing_a_task_has_nothing_to_refuse(self):
        self.assertEqual((), self.refuse("F001", UNPLACED))

    def test_unplacing_a_task_with_a_position_is_refused(self):
        refused = self.refuse("F001", UNPLACED, Position(LAST))

        self.assertEqual(1, len(refused))
        self.assertIn("no position to give it", refused[0].reason)

    def test_a_task_cannot_be_placed_relative_to_itself(self):
        refused = self.refuse("F001", None, Position(AFTER, "F001"))

        self.assertIn("relative to itself", refused[0].reason)

    def test_every_reason_that_applies_is_reported_at_once(self):
        refused = self.refuse("F005", "v9")

        self.assertEqual(2, len(refused))


class PlacementTest(PlacementFixture):
    """What placing a task writes, and what it leaves alone."""

    def place(self, task_id: str, milestone=None, position=None):
        roadmap = self.roadmap()
        task = roadmap.task(task_id)
        planned = placement.plan(roadmap, task, milestone, position)
        placement.perform(planned)
        return planned

    def test_it_writes_the_milestone_and_the_position_together(self):
        self.place("F005", "v2", Position(AFTER, "F003"))

        self.assertIn("milestone: v2\n",
                      self.meta_of("F005").read_text(encoding="utf-8"))
        self.assertEqual(("F003", "F005", "F004"),
                         entries(self.second.read_text(encoding="utf-8")))

    def test_moving_a_task_takes_it_out_of_the_old_list(self):
        self.place("F001", "v2", Position(FIRST))

        self.assertEqual(("F002",),
                         entries(self.first.read_text(encoding="utf-8")))
        self.assertEqual(("F001", "F003", "F004"),
                         entries(self.second.read_text(encoding="utf-8")))

    def test_the_field_is_written_after_both_lists(self):
        planned = self.place("F001", "v2", Position(FIRST))

        self.assertEqual([self.first, self.second, self.meta_of("F001")],
                         [write.path for write in planned.writes])

    def test_a_reorder_touches_the_milestone_and_nothing_else(self):
        before = self.meta_of("F001").read_text(encoding="utf-8")

        planned = self.place("F001", None, Position(LAST))

        self.assertEqual([self.first],
                         [write.path for write in planned.writes])
        self.assertEqual(("F002", "F001"),
                         entries(self.first.read_text(encoding="utf-8")))
        self.assertEqual(before, self.meta_of("F001")
                         .read_text(encoding="utf-8"))

    def test_unplacing_a_task_clears_the_field_and_the_list(self):
        self.place("F001", UNPLACED)

        self.assertIn("milestone:\n",
                      self.meta_of("F001").read_text(encoding="utf-8"))
        self.assertEqual(("F002",),
                         entries(self.first.read_text(encoding="utf-8")))

    def test_a_list_that_never_held_the_id_is_said_out_loud(self):
        """Silence there reads as a command that did nothing."""
        set_field(self.meta_of("F005"), "milestone", "v2")

        planned = self.place("F005", UNPLACED)

        self.assertEqual(("v2 did not list F005",), planned.notes)

    def test_a_list_that_did_hold_the_id_needs_no_note(self):
        planned = self.place("F004", UNPLACED)

        self.assertEqual((), planned.notes)

    def test_the_section_comment_survives_every_edit(self):
        self.place("F001", "v2", Position(FIRST))

        self.assertIn("  # the toil\n",
                      self.first.read_text(encoding="utf-8"))

    def test_an_anchor_the_list_does_not_carry_writes_nothing(self):
        """The refusal is a plan that never returns, not a rollback."""
        before = (self.first.read_text(encoding="utf-8"),
                  self.meta_of("F001").read_text(encoding="utf-8"))

        with self.assertRaises(TaskError):
            self.place("F001", "v2", Position(AFTER, "F999"))

        self.assertEqual(before,
                         (self.first.read_text(encoding="utf-8"),
                          self.meta_of("F001")
                          .read_text(encoding="utf-8")))

    def test_a_target_already_listing_the_task_takes_the_new_place(self):
        """Placing a task is also how a disagreement is repaired."""
        text = self.second.read_text(encoding="utf-8")
        self.second.write_text(insert(text, "F001", Position(FIRST)),
                               encoding="utf-8")

        self.place("F001", "v2", Position(LAST))

        self.assertEqual(("F003", "F004", "F001"),
                         entries(self.second.read_text(encoding="utf-8")))
        self.assertEqual(("F002",),
                         entries(self.first.read_text(encoding="utf-8")))


class DisagreementTest(PlacementFixture):
    """Both directions, over a roadmap the test bends out of shape."""

    def found(self) -> tuple[Disagreement, ...]:
        return disagreements(self.roadmap())

    def test_a_roadmap_that_agrees_with_itself_reports_nothing(self):
        self.assertEqual((), self.found())

    def test_a_task_whose_milestone_does_not_list_it(self):
        set_field(self.meta_of("F005"), "milestone", "v2")

        self.assertEqual(
            (Disagreement("F005", "names v2; v2 does not list it"),),
            self.found())

    def test_a_milestone_listing_a_task_that_names_another(self):
        set_field(self.meta_of("F001"), "milestone", "v2")

        self.assertIn(
            Disagreement("F001", "v1 lists it; the task names v2"),
            self.found())

    def test_a_milestone_listing_a_task_that_names_none(self):
        set_field(self.meta_of("F001"), "milestone", EMPTY)

        self.assertEqual(
            (Disagreement("F001", "v1 lists it; the task names none"),),
            self.found())

    def test_a_milestone_listing_an_id_no_task_carries(self):
        text = self.second.read_text(encoding="utf-8")
        self.second.write_text(insert(text, "F999", Position(LAST)),
                               encoding="utf-8")

        self.assertEqual(
            (Disagreement("F999", "v2 lists it; no task has that id"),),
            self.found())

    def test_a_task_naming_a_milestone_that_does_not_exist(self):
        set_field(self.meta_of("F005"), "milestone", "v9")

        self.assertEqual(
            (Disagreement("F005", "names v9; no milestone has that id"),),
            self.found())

    def test_one_task_moved_in_its_own_file_alone_is_two_findings(self):
        """Two files are wrong, and each of them is a line to repair."""
        set_field(self.meta_of("F001"), "milestone", "v2")

        found = [finding.reason for finding in self.found()
                 if finding.task_id == "F001"]

        self.assertEqual(["names v2; v2 does not list it",
                          "v1 lists it; the task names v2"], found)

    def test_findings_come_back_in_id_order(self):
        set_field(self.meta_of("F004"), "milestone", EMPTY)
        set_field(self.meta_of("F002"), "milestone", EMPTY)

        self.assertEqual(["F002", "F004"],
                         [finding.task_id for finding in self.found()])


class ReportPlacementTest(unittest.TestCase):
    """What the command says it did, before it does it."""

    def report(self, placed: Placement) -> str:
        output = io.StringIO()
        with redirect_stdout(output):
            report_placement(HERE, placed)
        return output.getvalue()

    def placed(self, previous: str, milestone: str,
               position=Position(AFTER, "F026")) -> Placement:
        return Placement(
            task_id="F014", previous_milestone=previous,
            milestone=milestone, position=position,
            writes=(Write(Path("meta.yml"), "", "F014 after F026"),),
        )

    def test_a_move_names_both_milestones_and_the_position(self):
        output = self.report(self.placed("v1", "v2"))

        self.assertEqual("F014: v1 -> v2, after F026",
                         output.splitlines()[0])

    def test_a_reorder_names_the_milestone_once(self):
        output = self.report(self.placed("v2", "v2"))

        self.assertEqual("F014: v2, after F026",
                         output.splitlines()[0])

    def test_unplacing_a_task_says_where_it_no_longer_is(self):
        output = self.report(self.placed("v1", "", position=None))

        self.assertEqual(f"F014: v1 -> {UNPLACED}",
                         output.splitlines()[0])

    def test_every_file_it_writes_is_named_with_what_it_does(self):
        output = self.report(self.placed("v1", "v2"))

        self.assertIn("meta.yml  F014 after F026", output)

    def test_a_list_that_did_not_carry_the_id_is_reported(self):
        placed = replace(self.placed("v1", ""),
                         notes=("v1 did not list F014",))

        self.assertIn("  v1 did not list F014", self.report(placed))


class PlaceCommandTest(unittest.TestCase):
    """The CLI, on the paths that refuse.

    ``place`` takes no ``--roadmap``, for ``accept``'s reason, so it
    writes the store of the repository it is run in — the fixture. Only
    the refusals are driven here; the writes are exercised against
    temporary stores above, and every refusal is asserted to have
    written nothing.
    """

    def milestone_files(self) -> dict:
        roadmap = load_roadmap(HERE.store)
        return {milestone.id:
                (roadmap.root / milestone.path / "meta.yml")
                .read_text(encoding="utf-8")
                for milestone in roadmap.milestones}

    def test_a_milestone_without_a_position_names_the_four_flags(self):
        before = self.milestone_files()

        code, output, errors = run_command("task", "place", "F001",
                                           "--milestone", "v1")

        self.assertEqual(EXIT_REFUSED, code)
        self.assertEqual("", output)
        for flag in ("--after", "--before", "--first", "--last"):
            self.assertIn(flag, errors)
        self.assertEqual(before, self.milestone_files())

    def test_an_unknown_id_fails_with_a_message_naming_it(self):
        code, output, errors = run_command("task", "place", "F999",
                                           "--last")

        self.assertEqual(1, code)
        self.assertEqual("", output)
        self.assertIn("F999", errors)

    def test_two_positions_at_once_are_not_a_position(self):
        with self.assertRaises(SystemExit):
            run_command("task", "place", "F014", "--first", "--last")


if __name__ == "__main__":
    unittest.main()
