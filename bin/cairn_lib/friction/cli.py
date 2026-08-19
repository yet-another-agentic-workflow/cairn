"""The ``friction`` group: read the inbox, print what is unjudged.

``list`` is the whole point: the reports the ledger has not judged,
printed verbatim, oldest first. It is what a retro pass starts from, and
it is deliberately the least clever command cairn ships — the pass reads
prose and decides, and a command that pre-grouped or pre-filtered would
be taking that decision with none of the context (P001).

``store`` prints where the inbox is. The store is outside the checkout,
so an agent about to write a report cannot find it by looking around;
one command beats naming the path in four documents that then drift.

Nothing here writes. Reports are written by the activity that hit the
friction and the ledger by the pass, both by hand — the format is
``doc/friction/00-RULES.md``.
"""

from __future__ import annotations

import sys

from ..exits import EXIT_OK
from . import listing
from .errors import FrictionError
from .loading import load_inbox, store_of
from .model import Inbox, Report

# How wide a report id is before its date. Wide enough for the longest
# ``<skill>-<origin>`` pair in use, so the dates line up in one column.
_ID = 28

__all__ = ["EXIT_OK", "FrictionError", "add_group"]


def add_group(groups) -> None:
    """Register this group and its commands on the top-level parser."""
    parser = groups.add_parser(
        "friction",
        help="what got in the way, and has not been judged yet",
        description="Read-only queries over the friction store named by "
                    "friction.store in .cairn/cairn.yml. The store is "
                    "outside the checkout and is written by hand; "
                    "nothing here creates, edits or judges a report.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_list_command(commands)
    _add_store_command(commands)


def _run_list(arguments) -> int:
    inbox = load_inbox(arguments.configuration)
    _warn(inbox)
    shown = (listing.ordered(inbox.reports) if arguments.all
             else listing.pending(inbox))
    if arguments.paths:
        for report in shown:
            print(report.path)
        return EXIT_OK
    for report in shown:
        _print_report(arguments.configuration, report)
    sys.stdout.flush()
    print(_summary(inbox))
    return EXIT_OK


def _print_report(configuration, report: Report) -> None:
    """One report: where it came from, then what it says, verbatim."""
    print(f"{report.id:<{_ID}}{report.date or '?':<12}"
          f"{configuration.relative(report.path)}")
    print()
    print(report.body.strip("\n"))
    print()


def _summary(inbox: Inbox) -> str:
    """The count a reader keeps: how much is waiting, how much is done.

    Both halves count reports on disk, so they add up to what the store
    holds. An id the ledger judged with no report behind it is a
    warning rather than a number nobody can look at.
    """
    return (f"{len(listing.pending(inbox))} pending, "
            f"{len(listing.judged(inbox))} judged")


def _warn(inbox: Inbox) -> None:
    """What could not be read, on stderr. stdout stays the answer."""
    for warning in inbox.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    for report in listing.forgotten(inbox):
        print(f"warning: the ledger judged '{report}', which no report "
              f"in {inbox.store} carries", file=sys.stderr)


def _run_store(arguments) -> int:
    """Where the inbox is, whether or not it has been created."""
    print(store_of(arguments.configuration))
    return EXIT_OK


def _add_list_command(commands) -> None:
    parser = commands.add_parser(
        "list",
        help="the reports the ledger has not judged, oldest first",
        description="Print every report the ledger's 'judged' does not "
                    "name, verbatim and oldest first, then how many are "
                    "pending and how many are judged. It groups nothing "
                    "and hides nothing else — a dismissed item that has "
                    "recurred is the case the inbox exists for. An "
                    "empty inbox is an answer: the exit code stays 0.",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="include the reports a pass has already judged",
    )
    parser.add_argument(
        "--paths", action="store_true",
        help="print one path per line and nothing else",
    )
    parser.set_defaults(run=_run_list)


def _add_store_command(commands) -> None:
    parser = commands.add_parser(
        "store",
        help="where this project's friction store is",
        description="Print the directory named by friction.store in "
                    ".cairn/cairn.yml. It is outside the checkout, so "
                    "this is how an agent about to write a report finds "
                    "it. Printing it does not create it.",
    )
    parser.set_defaults(run=_run_store)
