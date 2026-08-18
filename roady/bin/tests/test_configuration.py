"""Tests for how roady finds a store, and what its file may say.

Every other suite passes ``--roadmap`` or builds a configuration, so the
one thing none of them can see is the step before that: the walk up from
the working directory, and what the file is allowed to declare.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.configuration import (  # noqa: E402
    CONFIGURATION_DIRECTORY,
    CONFIGURATION_FILE,
    Configuration,
    ConfigurationError,
    discover_root,
    for_directory,
    load,
)


class ConfigurationTestCase(unittest.TestCase):
    """A temporary repository, thrown away after each test."""

    def repository(self, text: str = "") -> Path:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        directory = root / CONFIGURATION_DIRECTORY
        directory.mkdir()
        (directory / CONFIGURATION_FILE).write_text(text,
                                                    encoding="utf-8")
        return root

    def configuration(self, text: str = "") -> Configuration:
        return load(self.repository(text))


class DiscoveryTest(ConfigurationTestCase):
    """Finding the repository, the way git finds ``.git``."""

    def test_a_repository_is_found_from_a_directory_below_it(self):
        root = self.repository()
        nested = root / "frontend" / "lib"
        nested.mkdir(parents=True)

        self.assertEqual(root.resolve(), discover_root(nested))

    def test_outside_a_repository_it_says_what_it_looked_for(self):
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)

        with self.assertRaises(ConfigurationError) as raised:
            discover_root(outside)

        message = str(raised.exception)
        self.assertIn(f"{CONFIGURATION_DIRECTORY}/{CONFIGURATION_FILE}",
                      message)
        self.assertIn(str(outside.resolve()), message)

    def test_the_file_is_roady_s_own_and_not_cairn_s(self):
        """One directory, one file per tool: a repository may hold
        either, and roady must work in one that has no cairn."""
        self.assertEqual("roady.yml", CONFIGURATION_FILE)


class DefaultsTest(ConfigurationTestCase):
    """What a repository gets when its file says nothing."""

    def test_an_empty_file_is_the_layout_this_repository_uses(self):
        found = self.configuration()

        self.assertEqual(found.root / "doc" / "roadmap", found.store)

    def test_the_overview_follows_the_store_when_it_is_not_declared(self):
        found = self.configuration("store: plan\n")

        self.assertEqual(found.root / "plan" / "gen" / "tasks.csv",
                         found.overview)

    def test_a_declared_overview_is_taken_as_it_is_written(self):
        found = self.configuration("overview: gen/tasks.csv\n")

        self.assertEqual(found.root / "gen" / "tasks.csv",
                         found.overview)

    def test_the_identity_is_who_roady_writes_as(self):
        found = self.configuration()

        self.assertEqual("roady", found.identity.name)
        self.assertEqual("roady@localhost", found.identity.email)

    def test_a_declared_identity_replaces_the_default(self):
        found = self.configuration(
            "identity:\n  name: board\n  email: board@example.com\n")

        self.assertEqual("board", found.identity.name)
        self.assertEqual("board@example.com", found.identity.email)


class PathTest(ConfigurationTestCase):
    """How a declared path is resolved."""

    def test_a_relative_path_hangs_off_the_repository_root(self):
        found = self.configuration("store: meta/plan\n")

        self.assertEqual(found.root / "meta" / "plan", found.store)

    def test_an_absolute_path_is_left_alone(self):
        found = self.configuration("store: /srv/roadmap\n")

        self.assertEqual(Path("/srv/roadmap"), found.store)

    def test_a_tilde_expands_to_the_home_directory(self):
        found = self.configuration("store: ~/roadmaps/here\n")

        self.assertEqual(Path.home() / "roadmaps" / "here", found.store)

    def test_a_path_outside_the_repository_keeps_its_absolute_form(self):
        found = self.configuration()

        self.assertEqual("/srv/elsewhere",
                         found.relative(Path("/srv/elsewhere")))


class RefusalTest(ConfigurationTestCase):
    """What is refused, and whether the message says which key."""

    def test_an_unknown_key_is_refused_by_name(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("stores: doc/roadmap\n")

        self.assertIn("stores", str(raised.exception))

    def test_an_unknown_identity_field_is_refused_by_name(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("identity:\n  signature: board\n")

        self.assertIn("identity.signature", str(raised.exception))

    def test_a_file_that_is_not_a_mapping_is_refused(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("- doc/roadmap\n")

        self.assertIn("mapping", str(raised.exception))

    def test_a_store_declared_as_a_number_is_refused(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("store: 12\n")

        self.assertIn("store", str(raised.exception))


class ThisRepositoryTest(unittest.TestCase):
    """The backstop the fixtures cannot give: the real repository."""

    def test_this_repository_declares_where_its_store_is(self):
        found = for_directory(Path(__file__))

        self.assertTrue((found.store / "schema.yml").is_file())
        self.assertTrue((found.store / "tasks").is_dir())


if __name__ == "__main__":
    unittest.main()
