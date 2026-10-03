"""Tests that this suite and the launcher run on the Python it declares.

``bin/roady`` runs through uv on the floor its inline metadata names, but
nothing makes the suite do the same: run by a bare ``python3`` that is
older, it imports the library directly and passes until a construct the
floor allows lands in it. This makes the wrong interpreter a failure
that names the floor and the command to run instead.

The floor is read from the launcher, never copied here. A copy would be
a second statement of the same fact, and the two could drift apart with
every test green. The launcher ships with the tool, so reading it is not
reading the repository the suite happens to be run in. cairn's suite
carries the same test against its own launcher; the two tools share no
code.

The reader is a line match rather than a TOML parse because it has to
work on exactly the interpreters it exists to refuse, and those have no
``tomllib``.

The launcher's own check states the floor a second time, as a literal:
reading the metadata there would put a file read and a parse in front of
every command. What keeps the two together is ``LauncherFloorTest``,
which runs the real launcher just below and at the declared floor.
"""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parents[1] / "roady"

_REQUIRES_PYTHON = re.compile(
    r'^# requires-python = ">=(\d+)\.(\d+)"$', re.MULTILINE)


def declared_floor(launcher_text: str) -> tuple[int, int]:
    """The ``requires-python`` floor in a launcher's script metadata.

    Raises:
        ValueError: the launcher declares none, which would otherwise
            read as "any interpreter will do".
    """
    match = _REQUIRES_PYTHON.search(launcher_text)
    if match is None:
        raise ValueError("the launcher declares no requires-python floor")
    return int(match[1]), int(match[2])


def below_floor(version: tuple, floor: tuple[int, int]) -> str | None:
    """Why ``version`` cannot run this suite, or None when it can."""
    if tuple(version[:2]) >= floor:
        return None
    wanted = f"{floor[0]}.{floor[1]}"
    found = ".".join(str(part) for part in version[:3])
    return (f"this suite runs on Python {wanted} or later, the floor "
            f"bin/{LAUNCHER.name} declares; this is {found}. Run it from "
            f"roady/ as:\n"
            f"  uv run --python {wanted} --with pyyaml "
            f"-m unittest discover -s bin/tests")


def run_launcher_reporting(version: tuple, unimportable: str | None = None
                           ) -> subprocess.CompletedProcess:
    """Run the real launcher with ``--help`` on an interpreter claiming
    to be ``version``, where the package ``unimportable`` names, if any,
    cannot be imported.

    The suite's own interpreter is at or above the floor, so the refusal
    can only be reached by making ``sys.version_info`` say otherwise
    before the launcher's first line runs; everything after that is the
    launcher's own code. A real interpreter below the floor may not get
    through the library's import at all, so a check placed after that
    import refuses nothing there; blocking the import is what makes the
    faked one fail the same way.
    """
    block = (f"sys.modules[{unimportable!r}] = None\n"
             if unimportable is not None else "")
    program = (f"import runpy, sys\n"
               f"{block}"
               f"sys.version_info = {tuple(version)!r}\n"
               f"sys.argv = [{str(LAUNCHER)!r}, '--help']\n"
               f"runpy.run_path({str(LAUNCHER)!r}, run_name='__main__')\n")
    return subprocess.run([sys.executable, "-c", program],
                          capture_output=True, text=True)


class ThisInterpreterTest(unittest.TestCase):

    def test_the_suite_runs_on_the_floor_the_launcher_declares(self):
        floor = declared_floor(LAUNCHER.read_text(encoding="utf-8"))

        reason = below_floor(tuple(sys.version_info), floor)

        if reason is not None:
            self.fail(reason)


class FloorTest(unittest.TestCase):

    def test_an_interpreter_below_the_floor_is_refused_naming_the_floor(
            self):
        reason = below_floor((3, 10, 12), (3, 11))

        self.assertIsNotNone(reason)
        self.assertIn("Python 3.11 or later", reason)
        self.assertIn("this is 3.10.12", reason)

    def test_the_refusal_names_the_command_that_runs_on_the_floor(self):
        reason = below_floor((3, 10, 12), (3, 11))

        self.assertIsNotNone(reason)
        self.assertIn("uv run --python 3.11 --with pyyaml", reason)

    def test_an_interpreter_at_or_above_the_floor_runs(self):
        for version in ((3, 11, 0), (3, 11, 16), (3, 13, 1)):
            with self.subTest(version=version):
                self.assertIsNone(below_floor(version, (3, 11)))

    def test_the_floor_is_whatever_the_launcher_declares(self):
        """Raising the launcher's floor raises the suite's with it."""
        header = ('#!/usr/bin/env -S uv run --script --quiet\n'
                  '# /// script\n'
                  '# requires-python = ">=3.12"\n'
                  '# dependencies = ["pyyaml"]\n'
                  '# ///\n')

        self.assertEqual((3, 12), declared_floor(header))

    def test_a_launcher_declaring_no_floor_is_an_error_not_no_floor(self):
        with self.assertRaises(ValueError):
            declared_floor('#!/usr/bin/env python3\n"""roady."""\n')


class LauncherFloorTest(unittest.TestCase):
    """uv only warns when UV_PYTHON names an interpreter below the floor,
    and ``python3 bin/roady`` bypasses uv; the launcher refuses both."""

    def test_the_launcher_refuses_an_interpreter_below_its_floor(self):
        major, minor = declared_floor(LAUNCHER.read_text(encoding="utf-8"))

        completed = run_launcher_reporting((major, minor - 1, 12),
                                           unimportable="roady_lib")

        self.assertEqual(1, completed.returncode)
        self.assertEqual("", completed.stdout)
        self.assertEqual(
            f"roady needs Python {major}.{minor} or later, this is "
            f"{major}.{minor - 1}.12; run bin/roady itself, which starts "
            f"it through uv, or, if you did, check UV_PYTHON\n",
            completed.stderr)

    def test_the_launcher_runs_on_its_floor(self):
        major, minor = declared_floor(LAUNCHER.read_text(encoding="utf-8"))

        completed = run_launcher_reporting((major, minor, 0))

        self.assertEqual(0, completed.returncode, completed.stderr)
        self.assertIn("usage: roady", completed.stdout)


if __name__ == "__main__":
    unittest.main()
