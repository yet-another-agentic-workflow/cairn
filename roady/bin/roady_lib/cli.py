"""Command line for roady: one entry point over the work records.

Every command sits under the noun that owns the data it reads, so the top
level knows a list of groups and nothing about any command. Adding a
group is one module exposing ``add_group(groups)``; adding a command to
a group is one ``add_parser`` call plus a handler inside that group.

Where the store is, and who roady commits as, is answered here once:
discovery walks up from the working directory for ``.cairn/roady.yml``,
and the resulting configuration is handed to the command as an argument
rather than left in a module variable.

roady is one half of a pair and shares no code with the other. cairn asks
it one question — which unfinished tasks touch a path — by running
``roady task touching``, which is a command rather than an import on
purpose: the two ship separately, and a project may adopt either alone.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .configuration import for_directory
from .errors import RoadyError
from .exits import EXIT_ERROR
from .roadmap import cli as roadmap_cli
from .task import cli as task_cli

GROUPS = (roadmap_cli, task_cli)


def main(argv: list[str]) -> int:
    """Run one command. Returns the process exit code."""
    arguments = _parse_arguments(argv)
    try:
        arguments.configuration = for_directory(Path.cwd())
        return arguments.run(arguments)
    except (RoadyError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR


def build_parser() -> argparse.ArgumentParser:
    """The whole command tree, built without running anything.

    Separate from parsing so that the tree itself is an answerable
    question: ``bin/roady_tests/test_toolbox.py`` walks it to check that
    every command that ships has a row in ``doc/toolbox.md``. Reading
    ``--help`` text instead would make a documentation test depend on
    argparse's line wrapping.
    """
    parser = argparse.ArgumentParser(
        prog="roady",
        description="Read the work records: the roadmap, and the tasks "
                    "in it.",
    )
    groups = parser.add_subparsers(dest="group", required=True)
    for module in GROUPS:
        module.add_group(groups)
    return parser


def _parse_arguments(argv: list[str]) -> argparse.Namespace:
    return build_parser().parse_args(argv)
