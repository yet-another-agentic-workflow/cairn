"""Tests for the guard group: what it refuses, and what it lets past.

``inspect`` is a pure function over a command string, a working
directory, a repository root and the directories that repository pins
its toolchain in, so the table below is the guard's specification and
needs no repository, no shell and no harness.

The second half drives the command end to end, because the contract
with the harness is a shape on stdin and a shape on stdout, and neither
is visible from ``inspect``. Where the end-to-end answer depends on
git's list of worktrees, the repository is built in a temporary
directory; no worktree is ever added to this one.
"""

from __future__ import annotations

import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.cli import main  # noqa: E402
from cairn_lib.errors import CairnError  # noqa: E402
from cairn_lib.guard.command import (  # noqa: E402
    Checkout,
    inspect,
    segments,
)
from cairn_lib.guard.payload import read_request  # noqa: E402
from cairn_lib.guard.process_pattern import self_matching  # noqa: E402

ROOT = Path("/repo")
FRONTEND = "/repo/frontend"
MOBILE = "/repo/mobile"
DEEP = "/repo/frontend/lib/notes"
BACKEND = "/repo/backend"

# What a project gets when it declares no ``toolchain.pins``, which is
# what most of the table below is written against.
PINS = (ROOT / "frontend", ROOT / "mobile")


def refusal(command: str, cwd: str | None = str(ROOT),
            pins: tuple[Path, ...] = PINS):
    """``inspect`` in this repository's shape, for one command."""
    return inspect(command, cwd, ROOT, pins)


class FvmOutsideFrontendTest(unittest.TestCase):

    def test_fvm_from_the_repository_root_is_refused(self):
        violation = refusal("fvm flutter test")

        self.assertIsNotNone(violation)
        self.assertEqual("fvm", violation.program)
        self.assertEqual("the repository root", violation.directory)

    def test_the_refusal_carries_the_command_to_send_instead(self):
        violation = refusal("fvm flutter test")

        self.assertEqual("cd frontend && fvm flutter test",
                         violation.correction)

    def test_fvm_from_frontend_passes(self):
        self.assertIsNone(refusal("fvm flutter test", FRONTEND))

    def test_fvm_from_below_frontend_passes(self):
        self.assertIsNone(refusal("fvm flutter test", DEEP))

    def test_fvm_from_backend_is_refused(self):
        violation = refusal("fvm flutter test", BACKEND)

        self.assertIsNotNone(violation)
        self.assertEqual("backend/", violation.directory)

    def test_a_cd_into_frontend_first_passes(self):
        self.assertIsNone(refusal("cd frontend && fvm flutter test"))

    def test_a_quoted_cd_into_frontend_passes(self):
        self.assertIsNone(refusal('cd "frontend" && fvm dart format .'))

    def test_an_absolute_cd_into_frontend_passes(self):
        self.assertIsNone(
            refusal(f"cd {FRONTEND} && fvm flutter test", BACKEND))

    def test_a_cd_into_backend_is_refused(self):
        self.assertIsNotNone(refusal("cd backend && fvm flutter test"))

    def test_a_cd_back_out_of_frontend_is_refused(self):
        self.assertIsNotNone(
            refusal("cd frontend && cd .. && fvm flutter test"))

    def test_fvm_dart_is_the_pinned_form_and_passes(self):
        self.assertIsNone(refusal("fvm dart format .", FRONTEND))


class UnknownDirectoryTest(unittest.TestCase):
    """Where the directory cannot be established, the guard refuses.

    A false refusal costs one retry, and the reason carries the fix. A
    guard a drifted shell walks past costs the pattern it exists to
    stop.
    """

    def test_a_cd_onto_a_variable_is_refused(self):
        violation = refusal("cd $TARGET && fvm flutter test")

        self.assertIsNotNone(violation)
        self.assertIsNone(violation.directory)

    def test_a_cd_onto_a_substitution_is_refused(self):
        self.assertIsNotNone(
            refusal("cd $(git rev-parse --show-toplevel)/frontend "
                    "&& fvm flutter test"))

    def test_a_cd_with_no_argument_is_refused(self):
        self.assertIsNotNone(refusal("cd && fvm flutter test"))

    def test_a_cd_to_the_previous_directory_is_refused(self):
        self.assertIsNotNone(
            refusal("cd frontend && cd - && fvm flutter test"))

    def test_a_payload_without_a_working_directory_is_refused(self):
        violation = refusal("fvm flutter test", None)

        self.assertIsNotNone(violation)
        self.assertIsNone(violation.directory)

    def test_that_refusal_names_frontend_absolutely(self):
        violation = refusal("fvm flutter test", None)

        self.assertEqual(f"cd {FRONTEND} && fvm flutter test",
                         violation.correction)


class SubshellTest(unittest.TestCase):

    def test_a_cd_inside_a_subshell_covers_what_follows_it_there(self):
        self.assertIsNone(refusal("(cd frontend && fvm flutter test)"))

    def test_a_cd_inside_a_subshell_does_not_escape_it(self):
        violation = refusal("(cd frontend && ls) && fvm flutter test")

        self.assertIsNotNone(violation)
        self.assertEqual("the repository root", violation.directory)

    def test_the_correction_drops_the_parentheses(self):
        violation = refusal("(fvm flutter test)")

        self.assertEqual("cd frontend && fvm flutter test",
                         violation.correction)


class UnpinnedToolchainTest(unittest.TestCase):

    def test_bare_flutter_is_refused_wherever_it_runs(self):
        for directory in (str(ROOT), FRONTEND, DEEP, BACKEND):
            with self.subTest(directory=directory):
                self.assertIsNotNone(
                    refusal("flutter analyze", directory))

    def test_bare_dart_is_refused(self):
        violation = refusal("dart format .", FRONTEND)

        self.assertIsNotNone(violation)
        self.assertEqual("dart", violation.program)
        self.assertFalse(violation.pinned)

    def test_the_correction_inserts_the_pin(self):
        violation = refusal("cd frontend && flutter analyze")

        self.assertEqual("cd frontend && fvm flutter analyze",
                         violation.correction)

    def test_the_correction_needs_no_cd_from_frontend_itself(self):
        violation = refusal("flutter analyze", FRONTEND)

        self.assertEqual("fvm flutter analyze", violation.correction)

    def test_the_correction_reaches_frontend_from_another_directory(self):
        violation = refusal("flutter analyze", BACKEND)

        self.assertEqual("cd ../frontend && fvm flutter analyze",
                         violation.correction)

    def test_an_environment_prefix_does_not_hide_the_program(self):
        self.assertIsNotNone(refusal("FLUTTER_ROOT=/opt flutter test"))

    def test_flutter_later_in_a_chain_is_still_found(self):
        self.assertIsNotNone(
            refusal("cd frontend && echo starting && flutter test"))


class SeveralPinsTest(unittest.TestCase):
    """A project that pins more than one package.

    The list is the project's answer — ``toolchain.pins`` — and its
    order decides only one thing: where a call that names no package is
    sent.
    """

    ONLY_FRONTEND = (ROOT / "frontend",)
    MOBILE_FIRST = (ROOT / "mobile", ROOT / "frontend")

    def test_fvm_from_a_second_pin_passes(self):
        self.assertIsNone(refusal("fvm flutter test", MOBILE))

    def test_fvm_from_below_a_second_pin_passes(self):
        self.assertIsNone(
            refusal("fvm flutter test", f"{MOBILE}/lib/notes"))

    def test_a_directory_the_project_does_not_pin_is_refused(self):
        violation = refusal("fvm flutter test", MOBILE,
                            pins=self.ONLY_FRONTEND)

        self.assertIsNotNone(violation)
        self.assertEqual("mobile/", violation.directory)

    def test_the_refusal_names_every_pin_in_order(self):
        violation = refusal("fvm flutter test")

        self.assertEqual(("frontend/", "mobile/"), violation.pins)

    def test_the_correction_keeps_the_pin_the_call_was_headed_for(self):
        violation = refusal("cd mobile && flutter test")

        self.assertEqual("cd mobile && fvm flutter test",
                         violation.correction)

    def test_a_call_inside_a_pin_is_corrected_where_it_stands(self):
        violation = refusal("flutter test", MOBILE)

        self.assertEqual("fvm flutter test", violation.correction)

    def test_a_call_naming_no_pin_is_sent_to_the_first_declared(self):
        violation = refusal("flutter test")

        self.assertEqual("cd frontend && fvm flutter test",
                         violation.correction)

    def test_the_first_declared_is_the_project_order_not_the_alphabet(self):
        violation = refusal("flutter test", pins=self.MOBILE_FIRST)

        self.assertEqual("cd mobile && fvm flutter test",
                         violation.correction)

    def test_an_unknown_directory_still_reaches_a_pin_absolutely(self):
        violation = refusal("flutter test", None)

        self.assertEqual(f"cd {FRONTEND} && fvm flutter test",
                         violation.correction)

    def test_a_repository_pinned_at_its_root_passes_there(self):
        self.assertIsNone(
            refusal("fvm flutter test", str(ROOT), pins=(ROOT,)))


class PrefixWordTest(unittest.TestCase):
    """A word in front of a command is not the command."""

    def test_a_timed_call_is_still_the_call(self):
        violation = refusal("time fvm flutter test")

        self.assertIsNotNone(violation)
        self.assertEqual("cd frontend && fvm flutter test",
                         violation.correction)

    def test_a_loop_body_is_still_a_command(self):
        violation = refusal("for f in *.dart; do dart format $f; done")

        self.assertIsNotNone(violation)
        self.assertEqual("cd frontend && fvm dart format $f",
                         violation.correction)

    def test_the_correction_keeps_what_followed_the_call(self):
        violation = refusal(
            "cd frontend && flutter analyze > /tmp/analyze.txt")

        self.assertEqual(
            "cd frontend && fvm flutter analyze > /tmp/analyze.txt",
            violation.correction)

    def test_a_prefix_before_the_pinned_form_still_passes(self):
        self.assertIsNone(
            refusal("cd frontend && time fvm flutter test"))


class MentionedNotRunTest(unittest.TestCase):
    """Only the first word of a segment decides.

    A guard that rejected ``grep flutter`` would be turned off within a
    day, and then it would guard nothing.
    """

    def test_grepping_for_a_command_passes(self):
        self.assertIsNone(refusal('grep -rn "flutter test" doc/'))

    def test_echoing_a_command_passes(self):
        self.assertIsNone(refusal('echo "run dart format"'))

    def test_a_command_named_in_a_pipeline_stage_passes(self):
        self.assertIsNone(refusal("cat CLAUDE.md | grep fvm"))

    def test_a_path_holding_the_word_passes(self):
        self.assertIsNone(refusal("ls frontend/.fvm"))

    def test_a_heredoc_body_is_not_a_command(self):
        command = ("cat <<'EOF' > note.md\n"
                   "flutter analyze\n"
                   "fvm dart format .\n"
                   "EOF")

        self.assertIsNone(refusal(command))

    def test_a_command_after_a_heredoc_is_still_a_command(self):
        command = ("cat <<'EOF' > note.md\n"
                   "flutter analyze\n"
                   "EOF\n"
                   "fvm flutter test")

        self.assertIsNotNone(refusal(command))


class SegmentationTest(unittest.TestCase):

    def test_every_operator_starts_a_new_command(self):
        cut = segments("a && b || c ; d | e & f\ng")

        self.assertEqual(["a", "b", "c", "d", "e", "f", "g"],
                         [segment.program.text for segment in cut])

    def test_a_quoted_operator_does_not_split(self):
        cut = segments('echo "a && b"')

        self.assertEqual(1, len(cut))

    def test_the_source_of_a_segment_is_what_was_written(self):
        cut = segments('cd frontend && fvm dart format "a b"')

        self.assertEqual('fvm dart format "a b"', cut[1].source)

    def test_a_newline_inside_quotes_does_not_split(self):
        cut = segments('echo "one\ntwo"')

        self.assertEqual(1, len(cut))


def placed(worktree: str) -> Checkout:
    """A checkout of the ``/repo`` repository, the default pins in it."""
    top = Path(worktree)
    return Checkout(worktree=top, root=top,
                    pins=(top / "frontend", top / "mobile"))


SIBLING = "/work/sibling"
NESTED = "/repo/.claude/worktrees/nested"
SCRATCH = "/scratch/agent/worktree"
CHECKOUTS = (placed("/repo"), placed(SIBLING), placed(NESTED),
             placed(SCRATCH))


def across(command: str, cwd: str | None = str(ROOT)):
    """``inspect`` handed every worktree of the repository."""
    return inspect(command, cwd, ROOT, PINS, CHECKOUTS)


class AnyCheckoutTest(unittest.TestCase):
    """fvm runs in a pin of any worktree the caller hands in.

    Each worktree carries the same packages, so the hook's pins placed
    in it are its pins; a refusal there is phrased and corrected as
    that worktree names things.
    """

    def test_fvm_in_a_pin_of_any_worktree_passes(self):
        for worktree in (SIBLING, NESTED, SCRATCH):
            with self.subTest(worktree=worktree):
                self.assertIsNone(
                    across("fvm flutter test", f"{worktree}/frontend"))

    def test_without_the_worktrees_the_same_call_is_refused(self):
        self.assertIsNotNone(
            refusal("fvm flutter test", f"{SIBLING}/frontend"))

    def test_at_another_worktrees_root_the_refusal_is_phrased_there(self):
        violation = across("fvm flutter test", SIBLING)

        self.assertEqual("the repository root", violation.directory)
        self.assertEqual(("frontend/", "mobile/"), violation.pins)
        self.assertEqual("cd frontend && fvm flutter test",
                         violation.correction)

    def test_the_correction_reaches_that_pin_from_the_calls_directory(
            self):
        violation = across(f"cd {SIBLING} && fvm flutter test")

        self.assertEqual("cd ../work/sibling/frontend && fvm flutter test",
                         violation.correction)

    def test_a_nested_worktree_is_judged_as_itself_not_as_main(self):
        """It is inside /repo as well; the deepest checkout decides."""
        violation = across("fvm flutter test", NESTED)

        self.assertEqual("the repository root", violation.directory)
        self.assertEqual("cd frontend && fvm flutter test",
                         violation.correction)

    def test_a_directory_in_no_worktree_is_refused_as_before(self):
        for cwd in ("/elsewhere", None):
            with self.subTest(cwd=cwd):
                self.assertEqual(refusal("fvm flutter test", cwd),
                                 across("fvm flutter test", cwd))

    def test_an_unknown_directory_is_refused_as_before(self):
        command = "cd $TARGET && fvm flutter test"

        self.assertEqual(refusal(command), across(command))


class SelfMatchingPatternTest(unittest.TestCase):
    """``pkill -f`` and ``pgrep -f`` whose pattern matches their shell.

    The shell running a call has the call's text as its command line,
    so a pattern that matches the text matches the shell.
    """

    def test_a_pattern_the_call_holds_is_refused_in_every_spelling(self):
        for command in ('pkill -f "cargo test"',
                        'pgrep -f "cargo test"',
                        'pgrep -af "cargo test"',
                        'pkill --full "cargo test"',
                        'pkill -u r -f "cargo test"',
                        'pkill --signal KILL -f "cargo test"',
                        'pkill "cargo test" -f',
                        "pkill -TSTP -f 'cargo test'",
                        "/usr/bin/pkill -f cargo",
                        'pkill -f "cargo.*test"',
                        "cargo run & sleep 5; pkill -f 'cargo run'"):
            with self.subTest(command=command):
                self.assertIsNotNone(self_matching(command))

    def test_the_value_of_an_option_is_not_the_pattern(self):
        """'root' names a user, which the call's text holds; the
        pattern is '^java', which it does not."""
        for command in ('pkill -f -u root "^java"',
                        'pkill -fu root "^java"',
                        'pgrep -f --euid root "^java"',
                        'pkill -u f "cargo test"'):
            with self.subTest(command=command):
                self.assertIsNone(self_matching(command))

    def test_the_correction_brackets_the_first_literal_character(self):
        found = self_matching('pkill -f "cargo test"')

        self.assertEqual('pkill -f "[c]argo test"', found.correction)

    def test_an_unquoted_pattern_is_quoted_in_the_correction(self):
        """An unquoted [c]argo is a glob the shell may expand."""
        found = self_matching("pkill -f cargo")

        self.assertEqual("pkill -f '[c]argo'", found.correction)

    def test_the_correction_passes_and_matches_what_the_call_matched(
            self):
        """An escape, a bracket expression and a group head are skipped,
        not bracketed."""
        lines = ("cargo test --release", "/x/.cargo/bin/serve",
                 "worker 3 run", "CARGO", "zq", "other")
        for command in ('pkill -f "cargo test"',
                        'pgrep -f "worker.*run"',
                        r"pkill -f '\.cargo'",
                        r"pkill -f '\d+|cargo'",
                        "pkill -f '[xyz]q|cargo'",
                        "pkill -f '(?i)cargo'"):
            with self.subTest(command=command):
                found = self_matching(command)
                corrected = found.correction
                bracketed = shlex.split(corrected)[-1]

                self.assertIsNone(self_matching(corrected))
                self.assertEqual(
                    [bool(re.search(found.pattern, line)) for line in lines],
                    [bool(re.search(bracketed, line)) for line in lines])

    def test_what_is_not_a_self_matching_call_passes(self):
        for command in ('pkill -f "[c]argo test"',
                        'pkill "cargo test"',
                        "pgrep cargo",
                        "grep -rn pkill doc/",
                        'echo "pkill -f x"',
                        'pkill -f "^cargo"',
                        'pkill -f "$NAME"',
                        'pkill -f "`cat name`"'):
            with self.subTest(command=command):
                self.assertIsNone(self_matching(command))

    def test_ignore_case_is_read(self):
        command = "cargo run & pkill -{}f '[C]ARGO'"

        self.assertIsNone(self_matching(command.format("")))
        self.assertIsNotNone(self_matching(command.format("i")))

    def test_a_pattern_that_will_not_compile_is_refused(self):
        found = self_matching('pkill -f "*cargo"')

        self.assertIsNotNone(found)
        self.assertFalse(found.compiles)

    def test_the_refusal_says_which_segment_it_is(self):
        self.assertEqual(1, self_matching(
            'cd /tmp && pkill -f "cargo test"').position)


class PayloadTest(unittest.TestCase):

    def test_a_bash_call_is_read(self):
        request = read_request(io.StringIO(json.dumps({
            "tool_name": "Bash", "cwd": "/repo",
            "tool_input": {"command": "ls"},
        })))

        self.assertEqual("ls", request.command)
        self.assertEqual("/repo", request.cwd)

    def test_another_tool_is_not_this_guard_s_business(self):
        self.assertIsNone(read_request(io.StringIO(json.dumps({
            "tool_name": "Read", "tool_input": {"file_path": "a.dart"},
        }))))

    def test_input_that_is_not_json_is_not_an_error(self):
        self.assertIsNone(read_request(io.StringIO("not json")))

    def test_an_empty_stream_is_not_an_error(self):
        self.assertIsNone(read_request(io.StringIO("")))

    def test_a_payload_without_a_command_is_not_an_error(self):
        self.assertIsNone(read_request(io.StringIO(json.dumps({
            "tool_name": "Bash", "tool_input": {},
        }))))

    def test_a_missing_working_directory_reads_as_none(self):
        request = read_request(io.StringIO(json.dumps({
            "tool_name": "Bash", "tool_input": {"command": "ls"},
        })))

        self.assertIsNone(request.cwd)


def answer(payload: str) -> tuple[int, str]:
    """Run ``guard bash`` over this stdin, and collect what it said."""
    output = io.StringIO()
    original = sys.stdin
    sys.stdin = io.StringIO(payload)
    try:
        with redirect_stdout(output):
            code = main(["guard", "bash"])
    finally:
        sys.stdin = original
    return code, output.getvalue()


def call(command: str, cwd: str | None = "/repo") -> str:
    """A hook payload for one Bash call."""
    return json.dumps({"tool_name": "Bash", "cwd": cwd,
                       "tool_input": {"command": command}})


class CommandTest(unittest.TestCase):
    """The contract with the harness: a shape in, a shape out, exit 0."""

    def test_a_refusal_is_a_deny_payload(self):
        code, printed = answer(call("fvm flutter test",
                                    str(Path.cwd())))
        decision = json.loads(printed)["hookSpecificOutput"]

        self.assertEqual(0, code)
        self.assertEqual("PreToolUse", decision["hookEventName"])
        self.assertEqual("deny", decision["permissionDecision"])

    def test_the_reason_names_the_command_to_send_instead(self):
        _, printed = answer(call("fvm flutter test", str(Path.cwd())))
        reason = json.loads(printed)["hookSpecificOutput"][
            "permissionDecisionReason"]

        self.assertIn("cd frontend && fvm flutter test", reason)

    def test_an_allowed_call_says_nothing_at_all(self):
        code, printed = answer(call("ls -l", str(Path.cwd())))

        self.assertEqual(0, code)
        self.assertEqual("", printed)

    def test_another_tool_passes_in_silence(self):
        code, printed = answer(json.dumps({
            "tool_name": "Read", "tool_input": {"file_path": "a.dart"},
        }))

        self.assertEqual(0, code)
        self.assertEqual("", printed)

    def test_unparsable_input_passes_in_silence(self):
        code, printed = answer("not json at all")

        self.assertEqual(0, code)
        self.assertEqual("", printed)

    def test_the_reason_names_the_pins_this_project_declares(self):
        _, printed = answer(call("fvm flutter test", str(Path.cwd())))
        reason = json.loads(printed)["hookSpecificOutput"][
            "permissionDecisionReason"]

        self.assertIn("frontend/ or mobile/", reason)

    def test_it_never_exits_non_zero(self):
        for payload in (call("fvm flutter test"), call("ls"), "",
                        "{}", "null"):
            with self.subTest(payload=payload[:20]):
                code, _ = answer(payload)

                self.assertEqual(0, code)


def git(directory: Path, *arguments: str) -> str:
    """Run git in ``directory`` under a fixed identity; fail loudly."""
    completed = subprocess.run(
        ["git", "-C", str(directory), "-c", "user.name=Test",
         "-c", "user.email=test@example.com", *arguments],
        capture_output=True, text=True, check=True,
    )
    return completed.stdout.strip()


def reason(printed: str) -> str:
    """The reason a deny payload gives."""
    return json.loads(printed)["hookSpecificOutput"][
        "permissionDecisionReason"]


class HookTestCase(unittest.TestCase):
    """The guard run as the hook runs it: from a repository's root."""

    def repository(self) -> Path:
        """A directory carrying an empty configuration: default pins."""
        root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        (root / ".cairn").mkdir()
        (root / ".cairn" / "cairn.yml").write_text("", encoding="utf-8")
        return root

    def answer_from(self, root: Path, command: str,
                    cwd: Path) -> tuple[int, str]:
        """``guard bash`` with the process standing in ``root``."""
        here = os.getcwd()
        os.chdir(root)
        try:
            return answer(call(command, str(cwd)))
        finally:
            os.chdir(here)


class WorktreeHookTest(HookTestCase):
    """The hook of the main checkout, asked about its other worktrees."""

    def setUp(self):
        parent = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, parent, ignore_errors=True)
        self.main = parent / "main"
        (self.main / ".cairn").mkdir(parents=True)
        (self.main / ".cairn" / "cairn.yml").write_text(
            "friction:\n  store: ../friction\n", encoding="utf-8")
        git(self.main, "init", "--quiet")
        git(self.main, "add", "-A")
        git(self.main, "commit", "--quiet", "-m", "configured")
        self.sibling = self.main.parent / "sibling"
        self.nested = self.main / ".claude" / "worktrees" / "nested"
        elsewhere = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, elsewhere, ignore_errors=True)
        self.scratch = elsewhere / "scratch"
        for worktree in (self.sibling, self.nested, self.scratch):
            git(self.main, "worktree", "add", "--quiet", "--detach",
                str(worktree))

    def test_fvm_in_a_pin_of_any_worktree_passes(self):
        for worktree in (self.sibling, self.nested, self.scratch):
            with self.subTest(worktree=worktree.name):
                code, printed = self.answer_from(
                    self.main, "fvm flutter test", worktree / "frontend")

                self.assertEqual(0, code)
                self.assertEqual("", printed)

    def test_fvm_at_another_worktrees_root_is_corrected_there(self):
        _, printed = self.answer_from(self.main, "fvm flutter test",
                                      self.sibling)

        self.assertIn("frontend/ or mobile/", reason(printed))
        self.assertIn("Run instead: cd frontend && fvm flutter test",
                      reason(printed))

    def test_a_listing_that_fails_keeps_the_refusal(self):
        for failure in (CairnError("no git"), RuntimeError("a bug")):
            with self.subTest(failure=type(failure).__name__):
                with mock.patch("cairn_lib.guard.cli.worktrees",
                                side_effect=failure):
                    code, printed = self.answer_from(
                        self.main, "fvm flutter test",
                        self.sibling / "frontend")

                self.assertEqual(0, code)
                self.assertIn('"deny"', printed)

    def test_a_call_not_refused_for_fvm_asks_git_nothing(self):
        """Not even for the configuration, whose friction store leaves
        the checkout and would be anchored by any other command."""
        for command, cwd in (("ls -l", self.main),
                             ("fvm flutter test", self.main / "frontend"),
                             ("flutter test", self.main)):
            with self.subTest(command=command):
                with mock.patch("cairn_lib.repository._git_output") as git:
                    self.answer_from(self.main, command, cwd)

                git.assert_not_called()


class NoGitHookTest(HookTestCase):
    """Outside git the guard answers exactly as it did: not silence."""

    def test_the_own_pin_passes_and_elsewhere_is_refused(self):
        root = self.repository()

        _, passed = self.answer_from(root, "fvm flutter test",
                                     root / "frontend")
        code, refused = self.answer_from(root, "fvm flutter test", root)

        self.assertEqual("", passed)
        self.assertEqual(0, code)
        self.assertIn("Run instead: cd frontend && fvm flutter test",
                      reason(refused))


class SelfMatchingHookTest(HookTestCase):
    """The pattern rule through the hook, and which rule answers first."""

    def test_a_self_matching_pkill_is_a_deny_payload_with_the_fix(self):
        root = self.repository()

        code, printed = self.answer_from(root, 'pkill -f "cargo test"',
                                         root)

        self.assertEqual(0, code)
        self.assertIn("pkill would kill it", reason(printed))
        self.assertIn('Run instead: pkill -f "[c]argo test"',
                      reason(printed))

    def test_the_refusal_is_for_whichever_call_comes_first(self):
        root = self.repository()
        pkill, fvm = 'pkill -f "cargo test"', "fvm flutter test"

        _, pkill_first = self.answer_from(root, f"{pkill}; {fvm}", root)
        _, fvm_first = self.answer_from(root, f"{fvm}; {pkill}", root)

        self.assertIn("pkill -f matches", reason(pkill_first))
        self.assertIn("fvm runs only from", reason(fvm_first))

    def test_every_input_still_exits_zero(self):
        root = self.repository()
        for command in ('pkill -f "*cargo"', "pgrep -f x", "pkill -f"):
            with self.subTest(command=command):
                code, _ = self.answer_from(root, command, root)

                self.assertEqual(0, code)


class ThisRepositoryTest(unittest.TestCase):
    """The backstop the fixtures cannot give: a real root.

    Every test above passes ``/repo``, so the root the command resolves
    could point anywhere and the suite would stay green. What the guard
    is about — a toolchain pinned to a directory — belongs to the
    project being worked on, not to cairn, so the root here is the one
    discovery finds and the assertion is that it found one.
    """

    def test_the_root_is_the_repository_this_tool_is_run_in(self):
        from cairn_lib.configuration import (CONFIGURATION_DIRECTORY,
                                             CONFIGURATION_FILE,
                                             discover_root)

        root = discover_root(Path(__file__))

        self.assertTrue((root / CONFIGURATION_DIRECTORY /
                         CONFIGURATION_FILE).is_file())

    def test_the_documented_commands_are_the_ones_that_pass(self):
        from cairn_lib.configuration import discover_root, load

        root = str(discover_root(Path(__file__)))
        pins = load(Path(root)).toolchain_pins
        for command in ("cd frontend && fvm dart format .",
                        "cd frontend && fvm flutter analyze",
                        "cd frontend && fvm flutter test",
                        "cd backend  && ./gradlew test"):
            with self.subTest(command=command):
                self.assertIsNone(
                    inspect(command, root, Path(root), pins))


if __name__ == "__main__":
    unittest.main()
