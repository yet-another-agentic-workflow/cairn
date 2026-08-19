"""Command line for cairn: one entry point over the project's records.

Every command sits under the noun that owns the data it reads, so the top
level knows a list of groups and nothing about any command. Adding a
group is one module exposing ``add_group(groups)``; adding a command to
a group is one ``add_parser`` call plus a handler inside that group.

A group loads what it needs itself. What *is* answered here once is
where the worked repository is and what it keeps where: discovery walks
up from the working directory, and the resulting configuration is handed
to the command as an argument rather than left in a module variable.

cairn is one half of a pair and shares no code with the other. The work
records belong to roady, and ``context`` obtains the one thing it needs
from them by running ``roady task touching`` — a command rather than an
import, because the two ship separately and a project may adopt either
alone.

Not every group reads a record. ``guard`` answers the harness rather
than a person, and its only input is the payload on its stdin. It says
so with ``reads_records=False`` and finds the root itself, because a
guard that failed on a missing configuration would refuse nothing and
say so loudly in front of every call.
``context`` owns no data at all: it asks the other groups' loaders one
question each and joins the answers, which is why it is the one group
that is a bare verb rather than a noun.

``friction`` is the one group whose data is outside the repository: the
inbox is shared by every worktree of a project, so the configuration
names it and the group reads it there.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .adr import cli as adr_cli
from .arch import cli as arch_cli
from .configuration import for_directory
from .context import cli as context_cli
from .errors import CairnError
from .exits import EXIT_ERROR
from .friction import cli as friction_cli
from .guard import cli as guard_cli
from .skills import cli as skills_cli

GROUPS = (adr_cli, arch_cli, context_cli, friction_cli, guard_cli,
          skills_cli)


def main(argv: list[str]) -> int:
    """Run one command. Returns the process exit code."""
    arguments = _parse_arguments(argv)
    try:
        if getattr(arguments, "reads_records", True):
            arguments.configuration = for_directory(Path.cwd())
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
        description="Read the project's records: the decisions, the "
                    "slice registries, and what governs a path.",
    )
    groups = parser.add_subparsers(dest="group", required=True)
    for module in GROUPS:
        module.add_group(groups)
    return parser


def _parse_arguments(argv: list[str]) -> argparse.Namespace:
    return build_parser().parse_args(argv)
