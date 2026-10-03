"""The ``roadmap`` group: questions about the backlog.

Every command is a subcommand of this group's parser, sharing the
loader, so a future ``roadmap validate`` or ``roadmap burndown`` is a
new ``add_parser`` call plus a handler. ``--roadmap`` is not declared
here: the entry point's parser class gives it to every command, and the
store it names arrives as ``configuration.store``.

Each handler loads the roadmap through ``_load``, so no command can
invent its own idea of what a task is. Loading happens per command rather
than in the entry point because a group with no roadmap to read must not
pay for one.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..exits import EXIT_ERROR, EXIT_OK
from .aging import Aging, read_aging
from .holders import read_holders
from .listing import status_lines
from .loading import RoadmapError, load_roadmap
from .model import Roadmap
from .ordering import (
    DEFAULT_SORT,
    DEPENDENCIES_KEY,
    SORT_KEYS,
    order_tasks,
    parse_sort,
)
from .overview import write_overview
from .ranking import recommend_next
from .reporting import build_payload, render_text
from .search import holding, search_lines

EXIT_NO_RECOMMENDATION = 2

__all__ = [
    "EXIT_ERROR",
    "EXIT_NO_RECOMMENDATION",
    "EXIT_OK",
    "RoadmapError",
    "add_group",
]


def add_group(groups) -> None:
    """Register this group and its commands on the top-level parser."""
    parser = groups.add_parser(
        "roadmap",
        help="questions about the backlog the store holds",
        description="Read-only roadmap tools. No roadmap file is "
                    "ever written.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_next_command(commands)
    _add_status_command(commands)
    _add_overview_command(commands)
    _add_search_command(commands)
    _add_store_command(commands)


def _load(arguments) -> Roadmap:
    """Every command works on one loaded roadmap; read it the same way."""
    return load_roadmap(arguments.configuration.store)


def _run_next(arguments) -> int:
    roadmap = _load(arguments)
    recommendation = recommend_next(roadmap)
    aging = _aging_of_the_winner(roadmap, recommendation)
    if arguments.json:
        print(json.dumps(build_payload(recommendation, roadmap, aging),
                         indent=2))
    else:
        print(render_text(recommendation, roadmap, aging))
    if recommendation.candidate is None:
        return EXIT_NO_RECOMMENDATION
    return EXIT_OK


def _aging_of_the_winner(roadmap: Roadmap, recommendation) -> Aging:
    """Whether the recommended task's plan predates what it waits on.

    The one task, not the board: this command's whole answer is the
    task a reader is about to pick up, and asking git about the rest of
    the board would be paid for on every invocation and read by nobody.
    """
    if recommendation.candidate is None:
        return Aging(())
    return read_aging(roadmap.root, roadmap,
                      (recommendation.candidate.task.id,))


def _run_status(arguments) -> int:
    roadmap = _load(arguments)
    holders = read_holders(roadmap.root, roadmap.tasks)
    aging = read_aging(roadmap.root, roadmap)
    order = order_tasks(roadmap, arguments.sort)
    for line in status_lines(roadmap, order.tasks, arguments.details,
                             holders.by_task, aging.task_ids):
        print(line)
    _report_warnings(roadmap, arguments.quiet,
                     (*order.warnings, *holders.warnings,
                      *aging.warnings))
    return EXIT_OK


def _run_store(arguments) -> int:
    """Where the store is, whether or not it has been created.

    The store is a sibling directory rather than a folder in the
    checkout, so an agent told to read the workflow cannot find it by
    looking around. One command beats naming the path in the skills and
    in every project's own instructions, which is where it drifted from
    before.

    Resolved, because this one points out of the repository: the
    declared '../roadmap' would otherwise be printed with the checkout
    still in it, and every path a reader built from it too.
    """
    print(arguments.configuration.store.resolve())
    return EXIT_OK


def _run_search(arguments) -> int:
    """The tasks holding the term on stdout, the store on stderr.

    The store goes first, and also when nothing matched: an empty
    answer reads as "no duplicate" whichever board it came from, so the
    line is what shows a worktree read the wrong one.
    """
    store = arguments.configuration.store.resolve()
    print(f"store: {store}", file=sys.stderr)
    found = holding(_load(arguments), arguments.term)
    for line in search_lines(found):
        print(line)
    if not found:
        print(f"no task in {store} holds '{arguments.term}'",
              file=sys.stderr)
    return EXIT_OK


def _run_overview(arguments) -> int:
    """Write the CSV where ``--output`` says, or where the store does.

    The store's own ``overview`` is the default for whichever store was
    read, the one ``--roadmap`` named included.
    """
    roadmap = _load(arguments)
    output_path = arguments.output or arguments.configuration.overview
    fields = write_overview(roadmap, output_path)
    _report_warnings(roadmap, arguments.quiet)
    print(f"{len(roadmap.tasks)} tasks, {len(fields)} columns "
          f"-> {output_path}")
    return EXIT_OK


def _report_warnings(roadmap: Roadmap, quiet: bool,
                     extra: tuple[str, ...] = ()) -> None:
    """Consistency warnings go to stderr, so stdout stays parsable."""
    if quiet:
        return
    for warning in (*roadmap.warnings, *extra):
        print(f"warning: {warning}", file=sys.stderr)


def _add_status_command(commands) -> None:
    parser = commands.add_parser(
        "status",
        help="list every task as "
             "'<milestone> <id> <status> <holder> <title>'",
    )
    parser.add_argument(
        "--sort", type=_sort_specification, default=DEFAULT_SORT,
        metavar="KEYS",
        help=f"comma-separated sort keys, strongest first (default: "
             f"{','.join(DEFAULT_SORT)}); one or more of "
             f"{', '.join(SORT_KEYS)}, and {DEPENDENCIES_KEY} to list "
             f"every task after the ones it depends on",
    )
    parser.add_argument(
        "-d", "--details", action="store_true",
        help="add the components and dependencies columns, marking a "
             "dependency the plan reaches after the task needing it",
    )
    parser.add_argument(
        "--quiet", action="store_true",
        help="suppress consistency warnings",
    )
    parser.set_defaults(run=_run_status)


def _add_next_command(commands) -> None:
    parser = commands.add_parser(
        "next", help="propose the next task to work on",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the recommendation as JSON",
    )
    parser.set_defaults(run=_run_next)


def _add_overview_command(commands) -> None:
    parser = commands.add_parser(
        "overview", aliases=["task-overview"],
        help="write a CSV of every task to gen/tasks.csv",
    )
    parser.add_argument(
        "--output", type=Path, default=None,
        help="CSV file to write (default: <roadmap>/gen/tasks.csv)",
    )
    parser.add_argument(
        "--quiet", action="store_true",
        help="suppress consistency warnings",
    )
    parser.set_defaults(run=_run_overview)


def _add_search_command(commands) -> None:
    parser = commands.add_parser(
        "search",
        help="list every task whose files hold a term, as "
             "'<id> <status> <title>'",
        description="Read every file of every task, in all three "
                    "tiers, for one fixed string, case ignored and "
                    "any run of whitespace, a line break too, taken as "
                    "one space; quote a phrase, and put '--' before a "
                    "term starting with '-': 'roadmap search -- -f'. "
                    "One line per task on stdout, by id. The store "
                    "searched is the first line on stderr, and no "
                    "match is an empty answer, exit 0.",
    )
    parser.add_argument("term", help="the word or phrase to look for")
    parser.set_defaults(run=_run_search)


def _add_store_command(commands) -> None:
    parser = commands.add_parser(
        "store",
        help="where this repository's work records are",
        description="Print the directory named by store in "
                    ".cairn/roady.yml, absolute. It is a sibling of "
                    "the checkout rather than a folder in it, so this "
                    "is how the workflow and the rules beside it are "
                    "found. A store outside the checkout is read from "
                    "the main worktree, so every worktree prints the "
                    "same one. Printing it does not create it.",
    )
    parser.set_defaults(run=_run_store)


def _sort_specification(text: str) -> tuple[str, ...]:
    """``--sort`` as argparse wants it: its own error type, its wording."""
    try:
        return parse_sort(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
