"""Command line for roady: one entry point over the work records.

Every command sits under the noun that owns the data it reads, so the top
level knows a list of groups and nothing about any command. Adding a
group is one module exposing ``add_group(groups)``; adding a command to
a group is one ``add_parser`` call plus a handler inside that group.

Where the store is, and who roady commits as, is answered here once:
discovery walks up from the working directory for a repository — a
``.cairn/roady.yml`` naming a store, or a store's pointer at one — and
the resulting configuration is handed to the command as an argument
rather than left in a module variable. A command that reads no record
says so with ``reads_records=False`` and is not handed one — the skills
ship with the tool, so asking for them outside a repository is a fair
question rather than a missing configuration.

``--roadmap`` is the entry point's, too: one option meaning the store,
declared by the parser class every group and every command is built
from, so it is accepted before the group, between group and command and
after the command — and a command added later takes it without asking.
It replaces the store and nothing else; which repository a command
works on stays the working directory's. In no repository it is the
fallback, and the store's parent stands in for one only for a command
that says it takes that guess with ``guesses_repository=True``.

roady is one half of a pair and shares no code with the other. cairn asks
it one question — which unfinished tasks touch a path — by running
``roady task touching``, which is a command rather than an import on
purpose: the two ship separately, and a project may adopt either alone.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .configuration import (
    Configuration,
    NoConfiguration,
    for_directory,
    store_configuration,
)
from .errors import RoadyError
from .exits import EXIT_ERROR
from .rfc import cli as rfc_cli
from .roadmap import cli as roadmap_cli
from .skills import cli as skills_cli
from .task import cli as task_cli

GROUPS = (roadmap_cli, rfc_cli, skills_cli, task_cli)


class RoadyParser(argparse.ArgumentParser):
    """A parser that declares ``--roadmap``, in every position.

    ``add_subparsers`` builds its parsers from the class of the parser
    it is called on, so every group and command parser is one of these
    and declares the option itself. ``SUPPRESS`` leaves it out of the
    namespace when it is not given, which is what keeps a command
    parser from overwriting a value given before the group.
    """

    def __init__(self, *arguments, **keywords):
        super().__init__(*arguments, **keywords)
        self.add_argument(
            "--roadmap", type=Path, default=argparse.SUPPRESS,
            metavar="STORE",
            help="the store to read and write, instead of the one "
                 ".cairn/roady.yml names; the repository worked on "
                 "stays the working directory's",
        )


def main(argv: list[str]) -> int:
    """Run one command. Returns the process exit code."""
    arguments = _parse_arguments(argv)
    try:
        if getattr(arguments, "reads_records", True):
            arguments.configuration = _configuration(arguments)
        return arguments.run(arguments)
    except (RoadyError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR


def _configuration(arguments) -> Configuration:
    """The repository's own, with the store ``--roadmap`` names.

    The flag replaces the store, read with its own ``roady.yml``, and
    keeps the root discovery found — ``None`` when the working
    directory is a store — and the anchor, so a file still names the
    store the way the repository declares it.

    Only ``NoConfiguration`` falls back; see :func:`_named_store_alone`.
    A store whose pointer no longer resolves has an answer and it is
    wrong, and ``--roadmap`` standing in for it would hand back a
    guessed repository while the file that needs repairing went
    unmentioned.
    """
    named = getattr(arguments, "roadmap", None)
    try:
        found = for_directory(Path.cwd())
    except NoConfiguration:
        if named is None:
            raise
        return _named_store_alone(arguments, named.resolve())
    if named is None:
        return found
    store = named.resolve()
    return Configuration.of_store(found.root, store,
                                  store_configuration(store),
                                  found.anchor)


def _named_store_alone(arguments, store: Path) -> Configuration:
    """The flag's store, where the working directory is in no repository.

    A project may hold work records without holding roady's
    configuration: cairn asks ``task touching`` about a store it names
    on the command line, in a repository that has a ``cairn.yml`` and
    no ``roady.yml``. The flag is the override, so it is also the
    fallback — and a command that names no store still fails the way it
    always did, saying what it looked for.

    The store's parent stands in for the repository, and that is a
    guess. Only a command declaring ``guesses_repository`` — the ones
    cairn asks, which read the store and print — is given it; every
    other one gets no root, as in a store, so a command that lands,
    configures or scans a working tree refuses or skips that half
    rather than act on a tree nobody named.
    """
    guessed = getattr(arguments, "guesses_repository", False)
    return Configuration.of(store.parent if guessed else None,
                            {"store": str(store)},
                            store_configuration(store))


def build_parser() -> argparse.ArgumentParser:
    """The whole command tree, built without running anything.

    Separate from parsing so that the tree itself is an answerable
    question: ``bin/roady_tests/test_toolbox.py`` walks it to check that
    every command that ships has a row in ``doc/toolbox.md``. Reading
    ``--help`` text instead would make a documentation test depend on
    argparse's line wrapping.
    """
    parser = RoadyParser(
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
