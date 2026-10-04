"""The backstop under ``doc/toolbox.md``: a command without a row is
treated as unshipped, so the page and the parser tree have to agree.

Both directions are checked. Forward, every command the real tree
registers appears on the page as an invocation somebody could paste.
Backward, every ``bin/roady`` invocation the page carries names a
command that exists, so a renamed or withdrawn command cannot leave a
row behind that still reads as true.

The page is shared with cairn and each suite reads its own half: this
one is blind to every ``bin/cairn`` row, and cairn's is blind to these.
Neither tool imports the other, here least of all.

A group that registers no subcommand would be read as a bare verb: what
follows it is an argument rather than a command. roady has none; the
branch is kept because the page is shared with a tool that does.

This reads the tree rather than ``--help`` text. Parsing help output is
what ``test_roady.py`` does for its own purpose; here it would make a
documentation test depend on argparse's line wrapping, and a page that
wrapped an invocation across two lines would pass while the invocation
was unusable.

Nothing here writes, and nothing here runs a command. That an example
still works, and that the rows which are not ``bin/roady`` still do,
stays judgement — the page says so rather than implying a coverage this
has not got.
"""

from __future__ import annotations

import argparse
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from roady_lib.cli import build_parser  # noqa: E402
from roady_lib.configuration import for_directory  # noqa: E402

# This repository, found the way a command finds it.
HERE = for_directory(Path(__file__))
# roady's own page. Not `HERE.root`: one `.cairn/` per
# repository, and roady is a directory inside cairn's.
TOOLBOX = Path(__file__).resolve().parents[2] / "doc" / "toolbox.md"

# What this tool is typed as, and the pages its rows point at. cairn
# has a file of the same shape beside its own suite: one page, two
# parser trees, and neither suite imports the other tool.
TOOL = "bin/roady"

REFERENCE_PAGES = ("reference/roadmap.md",
                   "reference/task.md",
                   "reference/rfc.md",
                   "reference/skills.md")

# ``bin/roady <group> <command>``, both bare words, on one line. The scan
# stops at the first flag, pipe or placeholder, so
# ``bin/roady roadmap status -d | grep '⚠'`` yields ("roadmap", "status")
# and ``bin/roady task --help`` yields nothing.
INVOCATION = re.compile(
    rf"{re.escape(TOOL)}[ \t]+([a-z][\w-]*)[ \t]+([a-z][\w-]*)")


def toolbox_text() -> str:
    return TOOLBOX.read_text(encoding="utf-8")


def subparsers(parser: argparse.ArgumentParser):
    """Every name this parser registers below it, name by name.

    ``_SubParsersAction`` is argparse's private shape and there is no
    public way to ask a parser what it registered. It is reached here
    and nowhere else, so a Python that renames it breaks one helper.
    """
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            yield from action.choices.items()


def canonical(parser: argparse.ArgumentParser):
    """The registered names, less the aliases.

    An alias registers a second name for the same parser object, so the
    dedupe is by identity rather than by string: ``overview`` and
    ``task-overview`` are one command, and the first name registered is
    the one a row has to carry.
    """
    seen: set[int] = set()
    for name, subparser in subparsers(parser):
        if id(subparser) in seen:
            continue
        seen.add(id(subparser))
        yield name, subparser


def shipped_invocations() -> list[str]:
    """Every invocation a row has to carry, under its canonical name.

    A group holding commands contributes one per command; a bare verb
    contributes itself, because there is no second word to name it by.
    """
    found: list[str] = []
    for group, group_parser in canonical(build_parser()):
        commands = [command for command, _ in canonical(group_parser)]
        if not commands:
            found.append(f"{TOOL} {group}")
            continue
        found.extend(f"{TOOL} {group} {command}"
                     for command in commands)
    return found


def registered_commands() -> set[tuple[str, str]]:
    """Every ``(group, command)`` that resolves, aliases included."""
    return {(group, command)
            for group, group_parser in subparsers(build_parser())
            for command, _ in subparsers(group_parser)}


def bare_groups() -> set[str]:
    """The groups whose next token is an argument, not a command."""
    return {group for group, group_parser in subparsers(build_parser())
            if not list(subparsers(group_parser))}


class EveryCommandHasARowTest(unittest.TestCase):

    def test_the_page_is_there(self):
        self.assertTrue(TOOLBOX.is_file(), f"no page at {TOOLBOX}")

    def test_every_shipped_command_is_named_on_the_page(self):
        text = toolbox_text()

        for invocation in shipped_invocations():
            with self.subTest(command=invocation):
                # assertTrue, not assertIn: the haystack is the whole
                # page, and a failure that prints it hides the one line
                # it is about.
                self.assertTrue(invocation in text,
                                f"no row for '{invocation}' in "
                                "doc/toolbox.md; a command without one "
                                "reads as unshipped")

    def test_the_tree_is_reachable_and_not_empty(self):
        """A walk that found nothing would pass the check above."""
        self.assertGreater(len(shipped_invocations()), 1)

    def test_every_group_holds_commands(self):
        """roady has no bare verb; cairn's ``context`` is the one that
        would need a row of its own."""
        self.assertEqual(set(), bare_groups())


class EveryRowNamesARealCommandTest(unittest.TestCase):

    def test_every_invocation_on_the_page_resolves(self):
        known = registered_commands()
        bare = bare_groups()

        for group, command in INVOCATION.findall(toolbox_text()):
            if group in bare:
                continue    # what follows a bare verb is a path
            with self.subTest(invocation=f"{group} {command}"):
                self.assertIn((group, command), known,
                              "doc/toolbox.md names a command the tree "
                              "does not register")

    def test_the_scan_finds_the_invocations_it_is_reading(self):
        """A regex that matched nothing would pass the check above."""
        found = INVOCATION.findall(toolbox_text())

        self.assertGreater(len(found), 1)


class ThePageStaysFrontMatterTest(unittest.TestCase):
    """A section that stopped linking to its reference started being one."""

    def test_every_reference_page_is_linked(self):
        text = toolbox_text()

        for page in REFERENCE_PAGES:
            with self.subTest(page=page):
                self.assertTrue(page in text,
                                f"doc/toolbox.md links no row to {page}")


if __name__ == "__main__":
    unittest.main()
