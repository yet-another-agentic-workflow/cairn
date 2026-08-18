"""Tests for the guard group: what it refuses, and what it lets past.

``inspect`` is a pure function over a command string, a working
directory and a repository root, so the table below is the guard's
specification and needs no repository, no shell and no harness.

The second half drives the command end to end, because the contract
with the harness is a shape on stdin and a shape on stdout, and neither
is visible from ``inspect``.
"""

from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.cli import main  # noqa: E402
from cairn_lib.guard.command import inspect, segments  # noqa: E402
from cairn_lib.guard.payload import read_request  # noqa: E402

ROOT = Path("/repo")
FRONTEND = "/repo/frontend"
DEEP = "/repo/frontend/lib/notes"
BACKEND = "/repo/backend"


def refusal(command: str, cwd: str | None = str(ROOT)):
    """``inspect`` in this repository's shape, for one command."""
    return inspect(command, cwd, ROOT)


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

    def test_it_never_exits_non_zero(self):
        for payload in (call("fvm flutter test"), call("ls"), "",
                        "{}", "null"):
            with self.subTest(payload=payload[:20]):
                code, _ = answer(payload)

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
        from cairn_lib.configuration import discover_root

        root = str(discover_root(Path(__file__)))
        for command in ("cd frontend && fvm dart format .",
                        "cd frontend && fvm flutter analyze",
                        "cd frontend && fvm flutter test",
                        "cd backend  && ./gradlew test"):
            with self.subTest(command=command):
                self.assertIsNone(
                    inspect(command, root, Path(root)))


if __name__ == "__main__":
    unittest.main()
