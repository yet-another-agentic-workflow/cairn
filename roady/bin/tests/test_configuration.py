"""Tests for how roady finds a repository, and what each file may say.

Every other suite passes ``--roadmap`` or builds a configuration, so the
one thing none of them can see is the step before that: the walk up from
the working directory, and which of the two shapes one ``roady.yml`` is
— a repository's marker, or the store's own configuration.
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
    NoConfiguration,
    discover_root,
    for_directory,
    load,
)


class ConfigurationTestCase(unittest.TestCase):
    """Temporary repositories and stores, thrown away after each test."""

    def directory(self) -> Path:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        return root.resolve()

    def declaring(self, directory: Path, text: str) -> Path:
        """Give ``directory`` a ``roady.yml`` saying ``text``."""
        inside = directory / CONFIGURATION_DIRECTORY
        inside.mkdir(exist_ok=True)
        (inside / CONFIGURATION_FILE).write_text(text, encoding="utf-8")
        return directory

    def repository(self, text: str = "store: doc/roadmap\n") -> Path:
        return self.declaring(self.directory(), text)

    def configuration(self, text: str = "",
                      store: str | None = None) -> Configuration:
        """One repository, read; ``store`` is what its store declares."""
        root = self.repository(text or "store: doc/roadmap\n")
        if store is not None:
            place = root / "doc" / "roadmap"
            place.mkdir(parents=True, exist_ok=True)
            self.declaring(place, store)
        return load(root)


class DiscoveryTest(ConfigurationTestCase):
    """Finding the repository, the way git finds ``.git``."""

    def test_a_repository_is_found_from_a_directory_below_it(self):
        root = self.repository()
        nested = root / "frontend" / "lib"
        nested.mkdir(parents=True)

        self.assertEqual(root, discover_root(nested))

    def test_outside_a_repository_it_says_what_it_looked_for(self):
        outside = self.directory()

        with self.assertRaises(NoConfiguration) as raised:
            discover_root(outside)

        message = str(raised.exception)
        self.assertIn(f"{CONFIGURATION_DIRECTORY}/{CONFIGURATION_FILE}",
                      message)
        self.assertIn(str(outside), message)

    def test_the_file_is_roady_s_own_and_not_cairn_s(self):
        """One directory, one file per tool: a repository may hold
        either, and roady must work in one that has no cairn."""
        self.assertEqual("roady.yml", CONFIGURATION_FILE)


class NestedStoreTest(ConfigurationTestCase):
    """A store inside its own repository needs no pointer at all."""

    def test_a_store_s_own_file_does_not_stop_the_walk(self):
        root = self.repository()
        store = root / "doc" / "roadmap"
        store.mkdir(parents=True)
        self.declaring(store, "identity:\n  name: board\n")

        self.assertEqual(root, discover_root(store))

class DefaultsTest(ConfigurationTestCase):
    """What a repository gets when its files say nothing."""

    def test_an_empty_file_is_the_layout_this_repository_uses(self):
        found = load(self.repository("store:\n"))

        self.assertEqual(found.root / "doc" / "roadmap", found.store)

    def test_the_overview_follows_the_store_when_it_is_not_declared(self):
        found = self.configuration("store: plan\n")

        self.assertEqual(found.root / "plan" / "gen" / "tasks.csv",
                         found.overview)

    def test_a_store_that_declares_nothing_takes_the_defaults(self):
        found = self.configuration()

        self.assertEqual("roady", found.identity.name)
        self.assertEqual(found.store / "gen" / "tasks.csv",
                         found.overview)


class StoreConfigurationTest(ConfigurationTestCase):
    """What the store's own file says, and what it is resolved against."""

    def test_the_identity_is_read_from_the_store_s_own_file(self):
        found = self.configuration(
            store="identity:\n  name: board\n"
                  "  email: board@example.com\n")

        self.assertEqual("board", found.identity.name)
        self.assertEqual("board@example.com", found.identity.email)

    def test_a_declared_overview_hangs_off_the_store_it_describes(self):
        found = self.configuration(store="overview: out/tasks.csv\n")

        self.assertEqual(found.store / "out" / "tasks.csv",
                         found.overview)

    def test_an_absolute_overview_is_left_alone(self):
        found = self.configuration(store="overview: /srv/tasks.csv\n")

        self.assertEqual(Path("/srv/tasks.csv"), found.overview)


class ShapeTest(ConfigurationTestCase):
    """One filename, two shapes, and nothing declared twice."""

    def test_a_repository_declaring_an_identity_is_refused_by_key(self):
        with self.assertRaises(ConfigurationError) as raised:
            load(self.repository("store: doc/roadmap\nidentity:\n"
                                 "  name: board\n"))

        self.assertIn("identity", str(raised.exception))

    def test_a_repository_declaring_an_overview_is_refused_by_key(self):
        with self.assertRaises(ConfigurationError) as raised:
            load(self.repository("store: doc/roadmap\n"
                                 "overview: gen/tasks.csv\n"))

        self.assertIn("overview", str(raised.exception))

    def test_a_store_declaring_a_store_is_read_as_a_repository(self):
        """The key is the whole of the distinction: a file naming a
        store marks the directory it is in, wherever that is."""
        directory = self.repository("store: board\n")

        self.assertEqual(directory, discover_root(directory))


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
            load(self.repository("stores: doc/roadmap\n"))

        self.assertIn("stores", str(raised.exception))

    def test_an_unknown_identity_field_is_refused_by_name(self):
        with self.assertRaises(ConfigurationError) as raised:
            self.configuration(store="identity:\n  signature: board\n")

        self.assertIn("identity.signature", str(raised.exception))

    def test_a_file_that_is_not_a_mapping_is_refused(self):
        with self.assertRaises(ConfigurationError) as raised:
            load(self.repository("- doc/roadmap\n"))

        self.assertIn("mapping", str(raised.exception))

    def test_a_store_declared_as_a_number_is_refused(self):
        with self.assertRaises(ConfigurationError) as raised:
            load(self.repository("store: 12\n"))

        self.assertIn("store", str(raised.exception))


class ThisRepositoryTest(unittest.TestCase):
    """The backstop the fixtures cannot give: the real repository."""

    def test_this_repository_declares_where_its_store_is(self):
        found = for_directory(Path(__file__))

        self.assertTrue((found.store / "schema.yml").is_file())
        self.assertTrue((found.store / "tasks").is_dir())


if __name__ == "__main__":
    unittest.main()
