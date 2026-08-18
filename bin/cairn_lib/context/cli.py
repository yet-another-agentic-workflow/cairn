"""The ``context`` group: one query, and it is the first one to run.

``bin/cairn context <path>`` answers "what governs this path?" — the
slice and what it may reach, the decisions and principles that bind it,
the traps aimed at it, and the unfinished tasks already in it. Four
reads and a hope, replaced by one command.

It is the only command in the tree that is a bare verb. Its four inputs
are four groups and none of them is its subject, so filing it under any
one of them would hide it from the other three; ``bin/README.md`` argues
that and sets the boundary a second exception would have to pass.

**It owns nothing.** No loader, no format, no cache — it calls the four
loaders and renders. Anything it needed that a group could answer was
lifted into that group instead, which is why ``Corpus.binding`` and
``Architecture.owning`` exist. It is also the reason this command can be
trusted the way ``adr`` and ``arch`` are: nothing here writes.

It pays for the roadmap load that ``adr for`` deliberately avoids,
because "which tasks are in this code" is one of the questions it was
asked.
"""

from __future__ import annotations

import json
import sys

from ..adr.loading import load_corpus
from ..adr.model import Corpus
from ..arch.loading import load_architecture
from ..arch.model import Architecture
from ..exits import EXIT_ERROR, EXIT_OK
from ..provider import touching
from ..repository import tracked_files
from .answer import answer
from .rendering import lines, payload

__all__ = [
    "EXIT_ERROR",
    "EXIT_OK",
    "add_group",
]


def add_group(groups) -> None:
    """Register this group on the top-level parser.

    A group with no subcommand: the token after ``context`` is a path,
    which is what makes it the exception in the tree.
    """
    parser = groups.add_parser(
        "context",
        help="everything that governs these paths, in one answer",
        description="The slice and its ports, the records that bind, "
                    "the traps that are about it, and the unfinished "
                    "tasks already in it. The query does not have to "
                    "exist. Nothing here writes.",
    )
    parser.add_argument(
        "path", nargs="+",
        help="repo-relative files or directories, one section each",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the answer as JSON, with what matched",
    )
    parser.set_defaults(run=_run_context)


def _run_context(arguments) -> int:
    configuration = arguments.configuration
    tracked = tuple(path.as_posix()
                    for path in tracked_files(configuration.root))
    corpus = load_corpus(configuration)
    architecture = load_architecture(configuration, tracked)
    tasks = touching(configuration, arguments.path)
    answers = [answer(query, corpus, architecture, tasks.touching)
               for query in arguments.path]
    if arguments.json:
        print(json.dumps(payload(answers), indent=2))
    else:
        for line in lines(answers):
            print(line)
    _report_unreadable(corpus, architecture)
    _warn(tasks.warnings)
    return EXIT_OK


def _report_unreadable(corpus: Corpus,
                       architecture: Architecture) -> None:
    """A record that could not be read is a warning, never a lost answer.

    It goes to stderr so that stdout stays parsable, and the two
    ``check`` commands are what turn the same thing into a finding.
    """
    for entry in (*corpus.unreadable, *architecture.unreadable):
        print(f"warning: {entry.path}: {entry.reason}", file=sys.stderr)


def _warn(warnings) -> None:
    """What the roadmap provider could not answer, on stderr.

    The other four sections are printed either way. A tool that died
    because an optional neighbour was absent would be worse than one
    that says which section is missing and why.
    """
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
