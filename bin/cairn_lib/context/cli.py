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
which would be true of the question and false of the file. So is a path
in another worktree nested inside this one — lexically inside the root,
and none of its files — and a relative path that names two files.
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
from ..repository import present_files, worktrees
from .answer import answer
from .errors import ContextError
from .query import Placed, place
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
        help="files or directories, absolute or relative. A relative "
             "path is read from here and from the root: the reading "
             "that exists is the one meant; two that exist as "
             "different files are refused; when neither exists, it is "
             "read from here. A path outside this checkout, or in "
             "another worktree nested in it, is refused",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the answer as JSON, with what matched",
    )
    parser.set_defaults(run=_run_context)


def _run_context(arguments) -> int:
    configuration = arguments.configuration
    asked = _queries(arguments.path, Path.cwd(), configuration.root)
    queries = list(dict.fromkeys(asked))
    present = tuple(path.as_posix()
                    for path in present_files(configuration.root))
    corpus = load_corpus(configuration)
    architecture = load_architecture(configuration, present)
    tasks = touching(configuration, queries)
    answered = {query: answer(query, corpus, architecture, tasks.touching)
                for query in queries}
    if arguments.json:
        # One entry per path given, repeats included: the JSON is a
        # contract, and a program counting its entries against its
        # arguments must not find one missing.
        print(json.dumps(payload([answered[query] for query in asked]),
                         indent=2))
    else:
        # Two spellings of one file are one question, so they print as
        # one; the merged header would otherwise list a file twice.
        for line in lines(list(answered.values())):
            print(line)
    _report_unreadable(corpus, architecture)
    _warn(tasks.warnings)
    return EXIT_OK


def _queries(paths: list[str], working_directory: Path,
             root: Path) -> list[str]:
    """Every path as the repository names it, in the order given.

    Raises:
        ContextError: a path names two files, lies outside the checkout,
            or lies in another worktree nested inside it. Nothing is
            answered then: an answer for the rest, printed above an
            error, is the confident wrong answer this refusal replaces.
    """
    placed = [place(path, working_directory, root) for path in paths]
    _refuse_rivals(placed, working_directory, root)
    outside = [query.typed for query in placed if query.form is None]
    if outside:
        raise ContextError(
            f"outside the checkout this was run in ({root}): "
            f"{', '.join(outside)}"
        )
    _refuse_other_worktrees(placed, root)
    return [query.form for query in placed]


def _refuse_rivals(placed: list[Placed], working_directory: Path,
                   root: Path) -> None:
    """Refuse a relative path whose two readings are two real files.

    Guessing would answer for one of them with the same confidence as
    for the other, and the caller could not tell which it got.
    """
    torn = [query for query in placed if query.rivals]
    if not torn:
        return
    readings = "; ".join(
        f"{query.typed} is {query.rivals[0]} from here and "
        f"{query.rivals[1]} from the root" for query in torn)
    raise ContextError(
        f"{readings} — both exist; give it as an absolute path, or ask "
        f"from the root ({root}) rather than from "
        f"{working_directory}"
    )


def _refuse_other_worktrees(placed: list[Placed], root: Path) -> None:
    """Refuse a path that is in another worktree nested inside this one.

    ``.claude/worktrees/<name>/`` is inside the root on paper, so the
    lexical test passes it; its files are that worktree's, and asked
    from here they would be answered "outside every registry". The
    deepest worktree holding a path is the one it belongs to.
    """
    listed = worktrees(root)
    own = listed.holding(root)
    elsewhere = [(query.typed, listed.holding(root / query.form))
                 for query in placed]
    foreign = [f"{typed} (in {holder})" for typed, holder in elsewhere
               if holder != own]
    if foreign:
        raise ContextError(
            f"in another worktree, not the checkout this was run in "
            f"({own}): {', '.join(foreign)}; ask from that worktree"
        )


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
