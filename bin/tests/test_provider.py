"""Tests for the seam: cairn asking the tool that holds the tasks.

Every case is a fake provider — a script on the path printing what a
real one would, or failing the way a real one fails. What is being
tested is not roady; it is that cairn reads a good answer correctly and
survives every bad one with a warning instead of a traceback.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.configuration import Configuration  # noqa: E402
from cairn_lib.provider import deriving, touching  # noqa: E402

TOUCHING = {
    "paths": [
        {"path": "frontend/lib/notes",
         "tasks": [{"id": "F055", "status": "backlog",
                    "title": "Persist the notes order",
                    "path": "tasks/backlog/F055-notes-order",
                    "matched": ["frontend/lib/notes/**"]}]},
        {"path": "backend/src", "tasks": []},
    ]
}

DERIVING = {"tasks": [{"id": "F066", "status": "done",
                       "title": "Query the decisions"}]}


class ProviderTestCase(unittest.TestCase):
    """A fake provider on the path, thrown away after each test."""

    def provider(self, body: str, name: str = "roady") -> Configuration:
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        script = directory / name
        script.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
        path = os.environ.get("PATH", "")
        os.environ["PATH"] = f"{directory}{os.pathsep}{path}"
        self.addCleanup(os.environ.__setitem__, "PATH", path)
        return Configuration.defaults(directory)

    def printing(self, document: dict) -> Configuration:
        return self.provider(f"cat <<'JSON'\n{json.dumps(document)}\nJSON")


class TouchingTest(ProviderTestCase):
    """The answer ``context`` joins into its own."""

    def test_each_queried_path_keeps_its_own_tasks(self):
        answer = touching(self.printing(TOUCHING),
                          ["frontend/lib/notes", "backend/src"])

        self.assertEqual(("F055",),
                         tuple(task.id for task
                               in answer.touching["frontend/lib/notes"]))
        self.assertEqual((), answer.touching["backend/src"])

    def test_every_field_the_block_prints_is_carried_over(self):
        answer = touching(self.printing(TOUCHING),
                          ["frontend/lib/notes"])
        task = answer.touching["frontend/lib/notes"][0]

        self.assertEqual("F055", task.id)
        self.assertEqual("backlog", task.status)
        self.assertEqual("Persist the notes order", task.title)
        self.assertEqual("tasks/backlog/F055-notes-order", task.path)
        self.assertEqual(("frontend/lib/notes/**",), task.matched)

    def test_a_good_answer_warns_about_nothing(self):
        answer = touching(self.printing(TOUCHING), ["backend/src"])

        self.assertEqual((), answer.warnings)

    def test_the_query_is_asked_of_the_configured_store(self):
        configuration = self.provider('echo "{\\"argv\\": \\"$*\\"}"')

        answer = touching(configuration, ["doc"])

        self.assertEqual({}, answer.touching)
        self.assertEqual((), answer.warnings)


class DerivingTest(ProviderTestCase):
    """The answer ``adr graph`` prints beside its own edges."""

    def test_the_links_come_back_in_the_order_they_were_given(self):
        answer = deriving(self.printing(DERIVING), "P001")

        self.assertEqual(("F066",),
                         tuple(link.id for link in answer.deriving))
        self.assertEqual("done", answer.deriving[0].status)
        self.assertEqual("Query the decisions", answer.deriving[0].title)


class DegradeTest(ProviderTestCase):
    """Every way the neighbour can be absent, and what it costs."""

    def assert_degrades(self, configuration, *expected: str):
        answer = touching(configuration, ["doc"])

        self.assertEqual({}, answer.touching)
        self.assertEqual(1, len(answer.warnings))
        for fragment in expected:
            self.assertIn(fragment, answer.warnings[0])

    def test_a_provider_that_is_not_installed_is_a_warning(self):
        elsewhere = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, elsewhere, ignore_errors=True)
        path = os.environ.get("PATH", "")
        os.environ["PATH"] = str(elsewhere)
        self.addCleanup(os.environ.__setitem__, "PATH", path)

        self.assert_degrades(Configuration.defaults(elsewhere),
                             "roady", "not found")

    def test_a_provider_that_fails_is_a_warning_naming_its_code(self):
        self.assert_degrades(self.provider("echo broke >&2\nexit 3"),
                             "exited 3", "broke")

    def test_output_that_will_not_parse_is_a_warning(self):
        self.assert_degrades(self.provider("echo 'not json at all'"),
                             "cannot read")

    def test_output_that_is_not_an_object_is_a_warning(self):
        self.assert_degrades(self.provider("echo '[1, 2]'"),
                             "not an object")

    def test_an_object_without_the_key_is_no_tasks_and_no_warning(self):
        answer = touching(self.printing({"other": []}), ["doc"])

        self.assertEqual({}, answer.touching)
        self.assertEqual((), answer.warnings)


if __name__ == "__main__":
    unittest.main()
