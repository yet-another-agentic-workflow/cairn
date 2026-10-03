"""Tests for what roady decides the working directory is in.

Every other suite passes ``--roadmap`` or builds a configuration, so the
one thing none of them can see is the step before that: the walk up from
the working directory, which of the two shapes one ``roady.yml`` is — a
repository's marker, or a store's own — and which wins when both are on
the way up.
"""

from __future__ import annotations

import os
import shutil
import subprocess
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
    discover,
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

        self.assertEqual(root, discover(nested).repository)

    def test_outside_a_repository_it_says_what_it_looked_for(self):
        outside = self.directory()

        with self.assertRaises(NoConfiguration) as raised:
            discover(outside)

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

        self.assertEqual(root, discover(store).repository)


class StoreTest(ConfigurationTestCase):
    """A store beside its repository answers for itself."""

    def sibling_store(self) -> Path:
        """A store with its own configuration and no checkout above it."""
        return self.declaring(self.directory(), "identity:\n"
                                                "  name: board\n")

    def test_a_store_is_what_the_walk_ends_at_when_there_is_no_checkout(
            self):
        store = self.sibling_store()

        found = discover(store)

        self.assertEqual(store, found.store)
        self.assertIsNone(found.repository)

    def test_it_is_found_from_a_task_directory_inside_it(self):
        """Where an agent actually stands: in the task it is editing."""
        store = self.sibling_store()
        inside = store / "tasks" / "backlog" / "F074-slug"
        inside.mkdir(parents=True)

        self.assertEqual(store, discover(inside).store)

    def test_a_store_has_no_root_because_there_is_no_working_tree(self):
        found = for_directory(self.sibling_store())

        self.assertIsNone(found.root)

    def test_the_store_is_its_own_directory(self):
        store = self.sibling_store()

        self.assertEqual(store, for_directory(store).store)

    def test_the_identity_is_the_one_the_store_declares(self):
        found = for_directory(self.sibling_store())

        self.assertEqual("board", found.identity.name)

    def test_the_overview_lands_under_the_store(self):
        found = for_directory(self.sibling_store())

        self.assertEqual(found.store / "gen" / "tasks.csv",
                         found.overview)

    def test_every_path_prints_absolute_when_there_is_no_root(self):
        """`relative` shortens against a repository, and there is none;
        an absolute path is the only one that resolves from anywhere."""
        found = for_directory(self.sibling_store())

        self.assertEqual(str(found.store / "tasks"),
                         found.relative(found.store / "tasks"))

    def test_a_directory_that_only_looks_like_a_store_is_not_one(self):
        """Recognition is the declaration, never the files a directory
        happens to hold."""
        pretender = self.directory()
        (pretender / "tasks").mkdir()
        (pretender / "schema.yml").write_text("", encoding="utf-8")

        with self.assertRaises(NoConfiguration):
            discover(pretender)


class PrecedenceTest(ConfigurationTestCase):
    """Which wins when both are on the way up."""

    def test_a_repository_above_a_store_wins(self):
        """A store inside its own checkout keeps `check` and `accept`
        working from inside it."""
        root = self.repository()
        store = root / "doc" / "roadmap"
        store.mkdir(parents=True)
        self.declaring(store, "identity:\n  name: board\n")

        found = discover(store)

        self.assertEqual(root, found.repository)
        self.assertIsNone(found.store)

    def test_the_repository_wins_from_below_the_nested_store_too(self):
        root = self.repository()
        store = root / "doc" / "roadmap"
        (store / "tasks").mkdir(parents=True)
        self.declaring(store, "overview:\n")

        self.assertEqual(root, discover(store / "tasks").repository)

    def test_the_nearest_repository_still_wins_over_one_above_it(self):
        outer = self.repository()
        inner = outer / "vendor" / "tool"
        inner.mkdir(parents=True)
        self.declaring(inner, "store: board\n")

        self.assertEqual(inner, discover(inner).repository)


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

        self.assertEqual(directory, discover(directory).repository)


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


class AnchorTest(ConfigurationTestCase):
    """Which store a worktree names, wherever the worktree sits.

    Repositories with git behind them, because the answer for a store
    leaving the checkout is the main worktree's, and git is what says
    which worktree that is.
    """

    def git(self, where: Path, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(where), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )
        return completed.stdout.strip()

    def main_checkout(self, store: str, below: str = "") -> Path:
        """A committed repository; ``below`` puts its ``.cairn/`` in a
        directory under the top rather than at it."""
        main = self.directory() / "work"
        holder = main / below
        holder.mkdir(parents=True)
        self.declaring(holder, f"store: {store}\n")
        self.git(main, "init", "--quiet")
        self.git(main, "add", "-A")
        self.git(main, "commit", "--quiet", "-m", "the configuration")
        return main

    def worktree(self, main: Path, where: Path) -> Path:
        self.git(main, "worktree", "add", "--quiet", str(where), "-b",
                 where.name)
        return where

    def nested(self, main: Path) -> Path:
        """Where Claude Code puts a worktree: two levels inside."""
        return self.worktree(main,
                             main / ".claude" / "worktrees" / "agent1")

    def store_from(self, directory: Path) -> Path:
        return Path(os.path.normpath(for_directory(directory).store))

    def test_a_nested_worktree_names_the_main_checkout_s_store(self):
        main = self.main_checkout("../roadmap")

        found = self.store_from(self.nested(main))

        self.assertEqual(main.parent / "roadmap", found)
        self.assertEqual(self.store_from(main), found)

    def test_a_worktree_beside_the_main_checkout_answers_as_before(self):
        main = self.main_checkout("../roadmap")
        beside = self.worktree(main, main.parent / "agent2")

        self.assertEqual(main.parent / "roadmap", self.store_from(beside))

    def test_a_worktree_far_from_the_main_checkout_names_its_store(self):
        main = self.main_checkout("../roadmap")
        elsewhere = self.worktree(main, self.directory() / "agent3")

        self.assertEqual(main.parent / "roadmap",
                         self.store_from(elsewhere))

    def test_a_store_inside_the_checkout_stays_each_worktree_s_own(self):
        main = self.main_checkout("doc/roadmap")
        nested = self.nested(main)

        self.assertEqual(nested / "doc" / "roadmap",
                         self.store_from(nested))

    def test_a_store_leaving_a_lower_cairn_but_not_the_checkout_stays(
            self):
        """`.cairn/` below the top: `../roadmap` is still inside the
        checkout, so every worktree keeps its own copy of it."""
        main = self.main_checkout("../roadmap", below="tools")
        nested = self.nested(main)

        self.assertEqual(main / "roadmap", self.store_from(main / "tools"))
        self.assertEqual(nested / "roadmap",
                         self.store_from(nested / "tools"))

    def test_a_lower_cairn_leaving_the_checkout_anchors_at_the_same_place(
            self):
        main = self.main_checkout("../../roadmap", below="tools")

        found = self.store_from(self.nested(main) / "tools")

        self.assertEqual(main.parent / "roadmap", found)

    def test_an_absolute_store_is_left_alone_in_a_nested_worktree(self):
        main = self.main_checkout("/srv/roadmap")

        self.assertEqual(Path("/srv/roadmap"),
                         self.store_from(self.nested(main)))

    def test_outside_any_git_repository_the_checkout_is_the_anchor(self):
        root = self.repository("store: ../roadmap\n")

        self.assertEqual(root.parent / "roadmap", self.store_from(root))

    def test_a_worktree_of_a_bare_repository_is_its_own_anchor(self):
        """A bare main has no working tree for a store to sit beside."""
        source = self.main_checkout("../roadmap")
        bare = source.parent / "bare.git"
        self.git(source.parent, "clone", "--quiet", "--bare",
                 str(source), str(bare))
        linked = self.directory() / "linked"
        self.git(bare, "worktree", "add", "--quiet", str(linked))

        self.assertEqual(linked.parent / "roadmap",
                         self.store_from(linked))

    def test_the_root_stays_the_worktree_the_command_was_run_in(self):
        main = self.main_checkout("../roadmap")
        nested = self.nested(main)

        self.assertEqual(nested, for_directory(nested).root)


class ThisRepositoryTest(unittest.TestCase):
    """The backstop the fixtures cannot give: the real repository."""

    def test_this_repository_declares_where_its_store_is(self):
        found = for_directory(Path(__file__))

        self.assertTrue((found.store / "schema.yml").is_file())
        self.assertTrue((found.store / "tasks").is_dir())


if __name__ == "__main__":
    unittest.main()
