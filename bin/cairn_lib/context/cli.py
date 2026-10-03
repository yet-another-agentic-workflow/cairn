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

**A path is asked as the repository names it**, whatever form it was
typed in (``query.py``), and before anything is loaded: a path outside
the checkout is refused rather than answered "outside every registry",
which would be true of the question and false of the file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ..adr.loading import load_corpus
from ..adr.model import Corpus
from ..arch.loading import load_architecture
from ..arch.model import Architecture
from ..exits import EXIT_ERROR, EXIT_OK
from ..provider import touching
from ..repository import present_files
from .answer import answer
from .errors import ContextError
from .query import repository_form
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
                    "exist. Several paths are one answer, each item "
                    "printed once. Nothing here writes.",
    )
    parser.add_argument(
        "path", nargs="+",
        help="files or directories: repo-relative, relative to here, or "
             "absolute; a path outside the checkout is refused",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the answer as JSON, with what matched",
    )
    parser.set_defaults(run=_run_context)


def _run_context(arguments) -> int:
    configuration = arguments.configuration
    queries = _queries(arguments.path, Path.cwd(), configuration.root)
    present = tuple(path.as_posix()
                    for path in present_files(configuration.root))
    corpus = load_corpus(configuration)
    architecture = load_architecture(configuration, present)
    tasks = touching(configuration, queries)
    answers = [answer(query, corpus, architecture, tasks.touching)
               for query in queries]
    if arguments.json:
        print(json.dumps(payload(answers), indent=2))
    else:
        for line in lines(answers):
            print(line)
    _report_unreadable(corpus, architecture)
    _warn(tasks.warnings)
    return EXIT_OK


def _queries(paths: list[str], working_directory: Path,
             root: Path) -> list[str]:
    """Every path as the repository names it, each once, in order given.

    Two spellings of one file are one question, so they print as one.

    Raises:
        ContextError: a path lies outside the checkout. Nothing is
            answered then: an answer for the rest, printed above an
            error, is the confident wrong answer this refusal replaces.
    """
    named = {path: repository_form(path, working_directory, root)
             for path in paths}
    outside = [path for path, form in named.items() if form is None]
    if outside:
        raise ContextError(
            f"outside the checkout this was run in ({root}): "
            f"{', '.join(outside)}"
        )
    return list(dict.fromkeys(named.values()))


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
