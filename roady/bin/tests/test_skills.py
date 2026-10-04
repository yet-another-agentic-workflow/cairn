"""Tests for the skills group: what ships, where it is, how it installs.

The skills live in the installation rather than in a project, so most
of these point the catalogue at a temporary directory instead of at the
real one — a fixture project would be the wrong shape, because nothing
here reads the configuration at all.

One class deliberately does read the real one. ``skills list`` is what
a project and a harness both resolve a name through, so frontmatter
that stopped parsing would be found by whoever next ran a skill rather
than here, and the failure would look like a missing procedure.

The property the design rests on is checked directly: an installed
skill is a link, so editing the source changes what the installed copy
reads. A copy would pass every other test in this file and fail the
only one that matters a week later.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import main  # noqa: E402
from roady_lib.exits import EXIT_OK  # noqa: E402
from roady_lib.skills import SkillError, catalogue, find, install  # noqa: E402
from roady_lib.skills.catalog import INSTALLED_NAME  # noqa: E402

WHERE = "roady_lib.skills.catalog.directory"


def a_skill(name: str, description: str = "When to reach for it.") -> str:
    return (f"---\nname: {name}\ndescription: >\n  {description}\n---\n\n"
            f"# {name}\n\nWhat it does.\n")


class SkillsTestCase(unittest.TestCase):
    """A skills directory of this test's own, and a place to install."""

    def setUp(self):
        self.skills = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.skills, ignore_errors=True)
        self.target = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.target, ignore_errors=True)
        patcher = patch(WHERE, return_value=self.skills)
        self.addCleanup(patcher.stop)
        patcher.start()

    def write(self, name: str, text: str = None) -> Path:
        path = self.skills / f"{name}.md"
        path.write_text(text if text is not None else a_skill(name),
                        encoding="utf-8")
        return path

    def run_command(self, *argv) -> tuple[int, str, str]:
        """Run the real entry point, wherever the caller happens to be."""
        out, errors = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(errors):
            code = main(list(argv))
        return code, out.getvalue(), errors.getvalue()


class WhatShipsTest(SkillsTestCase):

    def test_a_skill_is_its_name_and_its_description(self):
        self.write("task-prepare", a_skill("task-prepare", "Prepare it."))

        found = catalogue()

        self.assertEqual(1, len(found))
        self.assertEqual("task-prepare", found[0].name)
        self.assertEqual("Prepare it.", found[0].description)

    def test_they_come_back_in_name_order(self):
        for name in ("workflow-retro", "adr-audit", "design-sparring"):
            self.write(name)

        found = [skill.name for skill in catalogue()]

        self.assertEqual(["adr-audit", "design-sparring",
                          "workflow-retro"], found)

    def test_a_folded_description_arrives_as_one_line(self):
        """The frontmatter wraps at 72 columns; a reader wants a line."""
        self.write("task-split", "---\nname: task-split\n"
                                 "description: >\n  Break one task\n"
                                 "  into several.\n---\n\nBody.\n")

        self.assertEqual("Break one task into several.",
                         catalogue()[0].description)

    def test_a_file_with_no_frontmatter_is_refused_by_name(self):
        self.write("task-prepare", "# Prepare\n\nNo frontmatter here.\n")

        with self.assertRaises(SkillError) as raised:
            catalogue()

        self.assertIn("task-prepare.md", str(raised.exception))

    def test_frontmatter_that_never_closes_is_refused(self):
        self.write("task-prepare", "---\nname: task-prepare\n\nBody.\n")

        with self.assertRaises(SkillError) as raised:
            catalogue()

        self.assertIn("never closes", str(raised.exception))

    def test_a_name_disagreeing_with_its_file_is_refused(self):
        """Two ways to refer to one skill is one way to link it wrongly."""
        self.write("task-prepare", a_skill("prepare-task"))

        with self.assertRaises(SkillError) as raised:
            catalogue()

        self.assertIn("prepare-task", str(raised.exception))

    def test_a_missing_description_is_refused(self):
        self.write("task-prepare", "---\nname: task-prepare\n---\n\nB.\n")

        with self.assertRaises(SkillError) as raised:
            catalogue()

        self.assertIn("description", str(raised.exception))

    def test_an_installation_shipping_no_skills_says_so(self):
        shutil.rmtree(self.skills)

        with self.assertRaises(SkillError) as raised:
            catalogue()

        self.assertIn("ships no skills", str(raised.exception))


class FindingOneTest(SkillsTestCase):

    def test_it_answers_with_the_file_the_skill_is_written_in(self):
        written = self.write("task-execute")

        self.assertEqual(written, find("task-execute").path)

    def test_an_unknown_name_is_answered_with_the_known_ones(self):
        """A near miss is the common case, so the message is the list."""
        self.write("task-prepare")
        self.write("task-execute")

        with self.assertRaises(SkillError) as raised:
            find("task-prepair")

        message = str(raised.exception)
        self.assertIn("task-prepare", message)
        self.assertIn("task-execute", message)


class InstallingTest(SkillsTestCase):

    def test_each_skill_becomes_a_directory_holding_a_link(self):
        self.write("task-prepare")

        install(self.target)

        link = self.target / "task-prepare" / INSTALLED_NAME
        self.assertTrue(link.is_symlink())
        self.assertEqual(self.skills / "task-prepare.md", link.resolve())

    def test_editing_the_source_changes_what_the_installed_one_reads(self):
        """The whole reason it links rather than copies."""
        source = self.write("task-prepare")
        install(self.target)

        source.write_text(a_skill("task-prepare", "Changed."),
                          encoding="utf-8")

        link = self.target / "task-prepare" / INSTALLED_NAME
        self.assertIn("Changed.", link.read_text(encoding="utf-8"))

    def test_installing_twice_replaces_its_own_link(self):
        self.write("task-prepare")
        install(self.target)

        install(self.target)

        link = self.target / "task-prepare" / INSTALLED_NAME
        self.assertEqual(self.skills / "task-prepare.md", link.resolve())

    def test_a_file_somebody_else_put_there_is_refused_not_replaced(self):
        self.write("task-prepare")
        (self.target / "task-prepare").mkdir()
        (self.target / "task-prepare" / INSTALLED_NAME).write_text(
            "hand written", encoding="utf-8")

        with self.assertRaises(SkillError) as raised:
            install(self.target)

        self.assertIn("remove it", str(raised.exception))

    def test_a_target_that_is_not_there_yet_is_created(self):
        self.write("task-prepare")
        target = self.target / "deep" / "skills"

        install(target)

        self.assertTrue((target / "task-prepare" / INSTALLED_NAME)
                        .is_symlink())

    def test_a_shared_ancestor_makes_the_link_relative(self):
        """Both directories moving together has to survive it."""
        shared = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, shared, ignore_errors=True)
        skills, target = shared / "tool", shared / "project"
        skills.mkdir()
        (skills / "task-prepare.md").write_text(a_skill("task-prepare"),
                                                encoding="utf-8")
        with patch(WHERE, return_value=skills):
            install(target)

        link = target / "task-prepare" / INSTALLED_NAME
        self.assertFalse(os.path.isabs(os.readlink(link)))
        self.assertTrue(link.resolve().is_file())


class TheCommandsTest(SkillsTestCase):

    def test_list_prints_a_name_and_a_description_per_skill(self):
        self.write("task-prepare", a_skill("task-prepare", "Prepare it."))

        code, out, _ = self.run_command("skills", "list")

        self.assertEqual(EXIT_OK, code)
        self.assertIn("task-prepare", out)
        self.assertIn("Prepare it.", out)

    def test_list_with_paths_prints_files_and_nothing_else(self):
        written = self.write("task-prepare")

        code, out, _ = self.run_command("skills", "list", "--paths")

        self.assertEqual(EXIT_OK, code)
        self.assertEqual(str(written), out.strip())

    def test_path_prints_the_one_file(self):
        written = self.write("task-execute")

        code, out, _ = self.run_command("skills", "path", "task-execute")

        self.assertEqual(EXIT_OK, code)
        self.assertEqual(str(written), out.strip())

    def test_install_reports_where_each_one_went(self):
        self.write("task-prepare")

        code, out, _ = self.run_command("skills", "install",
                                        str(self.target))

        self.assertEqual(EXIT_OK, code)
        self.assertIn("task-prepare", out)
        self.assertIn("1 linked into", out)


class OutsideAnyRepositoryTest(SkillsTestCase):
    """The skills belong to the installation, so a project is optional.

    ``skills install`` is run once, from wherever the maintainer
    happens to be standing, and a group that demanded a configured
    repository to write links somewhere else would refuse exactly
    then.
    """

    def setUp(self):
        super().setUp()
        self.nowhere = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.nowhere, ignore_errors=True)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.nowhere)

    def test_list_answers_with_no_configuration_anywhere_above(self):
        self.write("task-prepare")

        code, out, _ = self.run_command("skills", "list")

        self.assertEqual(EXIT_OK, code)
        self.assertIn("task-prepare", out)

    def test_install_writes_with_no_configuration_anywhere_above(self):
        self.write("task-prepare")

        code, _, _ = self.run_command("skills", "install",
                                      str(self.target))

        self.assertEqual(EXIT_OK, code)
        self.assertTrue((self.target / "task-prepare" / INSTALLED_NAME)
                        .is_symlink())


class WhatThisInstallationShipsTest(unittest.TestCase):
    """The real catalogue, read the way every consumer reads it.

    Not a fixture: a skill whose frontmatter stopped parsing would
    otherwise be found by whoever next asked for it, and would look
    like a procedure that had gone missing.
    """

    def test_every_shipped_skill_parses_and_says_when_to_use_it(self):
        for skill in catalogue():
            with self.subTest(skill=skill.name):
                self.assertTrue(skill.description)
                self.assertTrue(skill.path.is_file())

    def test_it_ships_some(self):
        """A catalogue that found nothing would pass the check above."""
        self.assertGreater(len(catalogue()), 0)


class TheReviewSkillTest(unittest.TestCase):
    """``rfc-review`` is loaded by a small agent with nothing else in
    its context, so it is short, names commands rather than paths, and
    carries no task id the agent could go and read."""

    def setUp(self):
        self.text = find("rfc-review").path.read_text(encoding="utf-8")

    def test_it_is_listed(self):
        output = StringIO()
        with redirect_stdout(output):
            main(["skills", "list"])

        self.assertIn("rfc-review ", output.getvalue())

    def test_it_is_at_most_sixty_lines(self):
        self.assertLessEqual(len(self.text.splitlines()), 60)

    def test_it_names_no_path_and_no_task(self):
        self.assertNotIn("/", self.text)
        self.assertNotRegex(self.text, r"\b[A-Z][0-9]{3}\b")

    def test_it_reaches_everything_through_commands(self):
        for command in ("roady rfc show <ID>", "roady rfc path <ID>",
                        "roady rfc perspective <name>",
                        "roady rfc review <ID> --perspective <name> "
                        "--verdict <verdict>"):
            with self.subTest(command=command):
                self.assertIn(command, self.text)

    def test_it_says_perspective_prints_a_path_and_what_a_refusal_means(
            self):
        said = " ".join(self.text.split())

        self.assertIn("prints the path of that perspective's file", said)
        self.assertIn("If the command refuses, report its message and "
                      "stop this perspective", said)

    def test_it_forbids_a_humans_row(self):
        self.assertIn("Write or change a row whose `kind` is `human`.",
                      self.text)


if __name__ == "__main__":
    unittest.main()
