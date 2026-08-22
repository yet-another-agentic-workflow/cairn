"""The ``roadmap`` group: questions about the backlog.

Every command is a subcommand of this group's parser, sharing the loader
and the ``--roadmap`` option, so a future ``roadmap validate`` or
``roadmap burndown`` is a new ``add_parser`` call plus a handler.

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

from .. import link
from ..configuration import OVERVIEW_UNDER_STORE
from ..exits import EXIT_ERROR, EXIT_OK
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
    _add_store_command(commands)


def _load(arguments) -> Roadmap:
    """Every command works on one loaded roadmap; read it the same way.

    ``--roadmap`` overrides where that is; without it the store the
    configuration names is read, which is what the option's help text
    calls the default.
    """
    return load_roadmap(_roadmap_root(arguments))


def _roadmap_root(arguments) -> Path:
    """The roadmap directory this invocation works on."""
    if arguments.roadmap is not None:
        return arguments.roadmap.resolve()
    return arguments.configuration.store


def _run_next(arguments) -> int:
    roadmap = _load(arguments)
    recommendation = recommend_next(roadmap)
    if arguments.json:
        print(json.dumps(build_payload(recommendation, roadmap),
                         indent=2))
    else:
        print(render_text(recommendation, roadmap))
    if recommendation.candidate is None:
        return EXIT_NO_RECOMMENDATION
    return EXIT_OK


def _run_status(arguments) -> int:
    roadmap = _load(arguments)
    holders = read_holders(roadmap.root, roadmap.tasks)
    order = order_tasks(roadmap, arguments.sort)
    for line in status_lines(roadmap, order.tasks, arguments.details,
                             holders.by_task):
        print(line)
    _report_warnings(roadmap, arguments.quiet,
                     (*order.warnings, *holders.warnings))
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
    store = _roadmap_root(arguments).resolve()
    if arguments.link:
        return _run_link(arguments.configuration, store)
    print(store)
    return EXIT_OK


def _run_link(configuration, store: Path) -> int:
    """Let commands run from inside the store, on this machine.

    The store has no repository in it, so a command run there has
    nowhere to walk up to. The pointer answers that, and it is written
    once per clone rather than tracked: the checkout's path is this
    machine's, and every other clone's would be different.

    A store nested inside its repository already has an answer — the
    walk passes its configuration and reaches the marker above — so
    this refuses there rather than writing a file that would say what
    the tree already says. It refuses a store the repository does not
    name for the same reason: discovery checks the two agree, and a
    pointer written knowing they do not is one that fails on its first
    use.
    """
    root = configuration.root
    if _is_inside(store, root):
        raise RoadmapError(
            f"{store} is inside {root}, which already answers which "
            f"repository it belongs to: the walk up from it reaches "
            f"{root}/{link.CONFIGURATION_DIRECTORY}/roady.yml. No "
            f"pointer is written."
        )
    named = configuration.store.resolve()
    if store != named:
        raise RoadmapError(
            f"{root} names {named} as its store, not "
            f"{store}; a pointer from here would be refused the next "
            f"time it was read. Link the store the repository names, "
            f"or change what it names."
        )
    already = link.read(store) == root
    path = link.write(store, root)
    print(f"{path}: {'already named' if already else 'names'} {root}")
    if link.ensure_ignored(store):
        print(f"{store / link.IGNORE_FILE}: added "
              f"'{link.IGNORE_LINE}', so the pointer is never "
              f"committed")
    else:
        print(f"{store / link.IGNORE_FILE}: already ignores "
              f"'{link.IGNORE_LINE}'")
    return EXIT_OK


def _is_inside(directory: Path, root: Path) -> bool:
    """Whether ``directory`` is ``root`` or sits somewhere below it."""
    return directory == root or root in directory.parents


def _run_overview(arguments) -> int:
    roadmap = _load(arguments)
    output_path = arguments.output or _overview_file(arguments,
                                                     roadmap)
    fields = write_overview(roadmap, output_path)
    _report_warnings(roadmap, arguments.quiet)
    print(f"{len(roadmap.tasks)} tasks, {len(fields)} columns "
          f"-> {output_path}")
    return EXIT_OK


def _overview_file(arguments, roadmap: Roadmap) -> Path:
    """Where the CSV lands when ``--output`` does not say.

    The configuration's own answer, unless ``--roadmap`` pointed the
    command at a different store — in which case the overview belongs
    beside that one rather than beside the configured one.
    """
    configured = arguments.configuration
    if roadmap.root == configured.store:
        return configured.overview
    return roadmap.root / OVERVIEW_UNDER_STORE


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
    _add_roadmap_option(parser)
    parser.set_defaults(run=_run_status)


def _add_next_command(commands) -> None:
    parser = commands.add_parser(
        "next", help="propose the next task to work on",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the recommendation as JSON",
    )
    _add_roadmap_option(parser)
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
    _add_roadmap_option(parser)
    parser.set_defaults(run=_run_overview)


def _add_store_command(commands) -> None:
    parser = commands.add_parser(
        "store",
        help="where this repository's work records are",
        description="Print the directory named by store in "
                    ".cairn/roady.yml, absolute. It is a sibling of "
                    "the checkout rather than a folder in it, so this "
                    "is how the workflow and the rules beside it are "
                    "found. Printing it does not create it.",
    )
    parser.add_argument(
        "--link", action="store_true",
        help="write the pointer that lets commands run from inside "
             "the store, naming this checkout, and make sure the "
             "store ignores it; per clone, and idempotent",
    )
    _add_roadmap_option(parser)
    parser.set_defaults(run=_run_store)


def _sort_specification(text: str) -> tuple[str, ...]:
    """``--sort`` as argparse wants it: its own error type, its wording."""
    try:
        return parse_sort(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def _add_roadmap_option(parser: argparse.ArgumentParser) -> None:
    """Every command works on a roadmap directory; name it once here."""
    parser.add_argument(
        "--roadmap", type=Path, default=None,
        help="roadmap root directory (default: the store the "
             "configuration names, doc/roadmap/ unless it says "
             "otherwise)",
    )
