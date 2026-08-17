"""Command line for cairn: one entry point over the project's records.

Every command sits under the noun that owns the data it reads, so the top
level knows a list of groups and nothing about any command. Adding a
group is one module exposing ``add_group(groups)``; adding a command to
a group is one ``add_parser`` call plus a handler inside that group.

A group loads what it needs itself. The roadmap is not loaded here,
because a group that has no roadmap to read must not pay for one.

Not every group reads a record. ``guard`` answers the harness rather
than a person, and its only input is the payload on its stdin.
``context`` owns no data at all: it asks the other groups' loaders one
question each and joins the answers, which is why it is the one group
that is a bare verb rather than a noun.
"""

from __future__ import annotations

import argparse
import sys

from .adr import cli as adr_cli
from .arch import cli as arch_cli
from .context import cli as context_cli
from .errors import CairnError
from .exits import EXIT_ERROR
from .guard import cli as guard_cli
from .roadmap import cli as roadmap_cli
from .task import cli as task_cli

GROUPS = (roadmap_cli, task_cli, adr_cli, arch_cli, context_cli,
          guard_cli)


def main(argv: list[str]) -> int:
    """Run one command. Returns the process exit code."""
    arguments = _parse_arguments(argv)
    try:
        return arguments.run(arguments)
    except (CairnError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR


def build_parser() -> argparse.ArgumentParser:
    """The whole command tree, built without running anything.

    Separate from parsing so that the tree itself is an answerable
    question: ``bin/tests/test_toolbox.py`` walks it to check that every
    command that ships has a row in ``doc/toolbox.md``. Reading
    ``--help`` text instead would make a documentation test depend on
    argparse's line wrapping.
    """
    parser = argparse.ArgumentParser(
        prog="cairn",
        description="Read the project's records: the roadmap, and the "
                    "groups that follow it.",
    )
    groups = parser.add_subparsers(dest="group", required=True)
    for module in GROUPS:
        module.add_group(groups)
    return parser


def _parse_arguments(argv: list[str]) -> argparse.Namespace:
    return build_parser().parse_args(argv)
