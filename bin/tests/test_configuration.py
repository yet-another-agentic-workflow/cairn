"""Tests for how cairn finds a repository and reads what it keeps.

Every other suite builds a configuration and hands it to a loader, so
the one thing none of them can see is the step before that: the walk up
from the working directory, and what the file is allowed to say.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.configuration import (  # noqa: E402
    CONFIGURATION_DIRECTORY,
    CONFIGURATION_FILE,
    Configuration,
    ConfigurationError,
    discover_root,
    for_directory,
    load,
)


def repository(text: str = "") -> Path:
    """A temporary repository carrying the configuration ``text``."""
    root = Path(tempfile.mkdtemp())
    directory = root / CONFIGURATION_DIRECTORY
    directory.mkdir()
    (directory / CONFIGURATION_FILE).write_text(text, encoding="utf-8")
    return root


class ConfigurationTestCase(unittest.TestCase):
    """A temporary repository, thrown away after each test."""

    def repository(self, text: str = "") -> Path:
        root = repository(text)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        return root

    def configuration(self, text: str = "") -> Configuration:
        return load(self.repository(text))


class DiscoveryTest(ConfigurationTestCase):
    """Finding the repository, the way git finds ``.git``."""

    def test_a_repository_is_found_from_its_own_root(self):
        root = self.repository()

        self.assertEqual(root.resolve(), discover_root(root))

    def test_a_repository_is_found_from_a_directory_below_it(self):
        root = self.repository()
        nested = root / "frontend" / "lib" / "notes"
        nested.mkdir(parents=True)

        self.assertEqual(root.resolve(), discover_root(nested))

    def test_a_file_is_asked_as_the_directory_holding_it(self):
        root = self.repository()
        file = root / "README.md"
        file.write_text("", encoding="utf-8")

        self.assertEqual(root.resolve(), discover_root(file))

    def test_the_nearest_repository_wins_over_the_one_above_it(self):
        outer = self.repository()
        inner = outer / "vendor" / "tool"
        inner.mkdir(parents=True)
        (inner / CONFIGURATION_DIRECTORY).mkdir()
        (inner / CONFIGURATION_DIRECTORY / CONFIGURATION_FILE).write_text(
            "", encoding="utf-8")

        self.assertEqual(inner.resolve(), discover_root(inner))

    def test_outside_a_repository_it_says_what_it_looked_for(self):
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)

        with self.assertRaises(ConfigurationError) as raised:
            discover_root(outside)

        message = str(raised.exception)
        self.assertIn(f"{CONFIGURATION_DIRECTORY}/{CONFIGURATION_FILE}",
                      message)
        self.assertIn(str(outside.resolve()), message)


class DefaultsTest(ConfigurationTestCase):
    """What a repository gets when its file says nothing."""

    def test_an_empty_file_is_the_layout_this_repository_uses(self):
        root = self.repository()

        found = load(root)

        self.assertEqual(root.resolve() / "doc" / "adr", found.adr)
        self.assertEqual(root.resolve() / "doc" / "areas.yml",
                         found.areas)
        self.assertEqual(root.resolve() / "doc" / "principles",
                         found.principles)
        self.assertEqual(root.resolve() / "doc" / "roadmap",
                         found.roadmap_store)

    def test_a_declared_key_leaves_the_others_at_their_default(self):
        found = self.configuration("records:\n  adr: records/decisions\n")

        self.assertEqual(found.root / "records" / "decisions", found.adr)
        self.assertEqual(found.root / "doc" / "areas.yml", found.areas)

    def test_the_schema_is_read_from_the_corpus_directory(self):
        found = self.configuration("records:\n  adr: records/decisions\n")

        self.assertEqual(found.adr / "schema.yml", found.adr_schema)

    def test_the_roadmap_is_a_provider_and_a_store(self):
        found = self.configuration("roadmap:\n  store: plan\n")

        self.assertEqual("roady", found.roadmap_provider)
        self.assertEqual(found.root / "plan", found.roadmap_store)

    def test_an_undeclared_toolchain_is_pinned_where_flutter_pins_it(self):
        found = self.configuration()

        self.assertEqual((found.root / "frontend", found.root / "mobile"),
                         found.toolchain_pins)

    def test_a_project_pins_its_toolchain_where_it_says(self):
        found = self.configuration(
            "toolchain:\n  pins:\n    - app\n    - packages/design\n")

        self.assertEqual((found.root / "app",
                          found.root / "packages" / "design"),
                         found.toolchain_pins)

    def test_the_order_of_the_pins_is_the_order_declared(self):
        """The first is what a refusal suggests, so it is not sorted."""
        found = self.configuration(
            "toolchain:\n  pins:\n    - mobile\n    - frontend\n")

        self.assertEqual(found.root / "mobile", found.toolchain_pins[0])

    def test_a_project_that_records_no_friction_has_no_store(self):
        """The one path with no default: absent means unset, not
        a directory nobody created."""
        found = self.configuration()

        self.assertIsNone(found.friction_store)

    def test_a_declared_friction_store_is_resolved_like_the_rest(self):
        found = self.configuration("friction:\n  store: ../inbox\n")

        self.assertEqual(found.root / ".." / "inbox",
                         found.friction_store)


class PathTest(ConfigurationTestCase):
    """How a declared path is resolved."""

    def test_a_relative_path_hangs_off_the_repository_root(self):
        found = self.configuration("records:\n  areas: meta/areas.yml\n")

        self.assertEqual(found.root / "meta" / "areas.yml", found.areas)

    def test_an_absolute_path_is_left_alone(self):
        found = self.configuration("roadmap:\n  store: /srv/roadmap\n")

        self.assertEqual(Path("/srv/roadmap"), found.roadmap_store)

    def test_a_tilde_expands_to_the_home_directory(self):
        found = self.configuration("roadmap:\n  store: ~/roadmaps/here\n")

        self.assertEqual(Path.home() / "roadmaps" / "here",
                         found.roadmap_store)

    def test_a_path_outside_the_repository_keeps_its_absolute_form(self):
        found = self.configuration()

        self.assertEqual("/srv/elsewhere",
                         found.relative(Path("/srv/elsewhere")))

    def test_a_path_inside_the_repository_loses_the_root(self):
        found = self.configuration()

        self.assertEqual("doc/adr", found.relative(found.adr))


class RefusalTest(ConfigurationTestCase):
    """What is refused, and whether the message says which key."""

    def test_an_unknown_key_is_refused_by_name(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("records:\n  adrs: doc/adr\n")

        self.assertIn("records.adrs", str(raised.exception))

    def test_an_unknown_section_is_refused_by_name(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("worklog:\n  store: doc/worklog\n")

        self.assertIn("worklog", str(raised.exception))

    def test_an_unknown_roadmap_provider_is_refused(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("roadmap:\n  provider: github\n")

        self.assertIn("github", str(raised.exception))
        self.assertIn("roady", str(raised.exception))

    def test_a_file_that_is_not_a_mapping_is_refused(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("- doc/adr\n")

        self.assertIn("mapping", str(raised.exception))

    def test_a_missing_file_names_the_path_it_looked_at(self):
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)

        with self.assertRaises(ConfigurationError) as raised:
            load(outside)

        self.assertIn(CONFIGURATION_FILE, str(raised.exception))

    def test_a_single_pin_written_as_one_string_is_refused(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("toolchain:\n  pins: frontend\n")

        self.assertIn("toolchain.pins", str(raised.exception))
        self.assertIn("list", str(raised.exception))

    def test_an_empty_pin_list_is_refused(self):
        """Nowhere to run is not a rule; a project that wants no guard
        removes the hook."""
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("toolchain:\n  pins: []\n")

        self.assertIn("toolchain.pins", str(raised.exception))

    def test_a_path_declared_as_a_number_is_refused(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration("records:\n  areas: 12\n")

        self.assertIn("records.areas", str(raised.exception))


class ThisRepositoryTest(unittest.TestCase):
    """The backstop the fixtures cannot give: the real repository."""

    def test_this_repository_declares_where_its_records_are(self):
        found = for_directory(Path(__file__))

        self.assertTrue(found.adr_schema.is_file())
        self.assertTrue(found.areas.is_file())
        self.assertTrue(found.principles.is_dir())
        self.assertTrue(found.slices.is_file())
        self.assertTrue(found.traps.is_file())
        self.assertTrue((found.roadmap_store / "schema.yml").is_file())


if __name__ == "__main__":
    unittest.main()
