"""The ``rfc`` group's command line: parse, call, print.

``check`` reads every RFC against the store's schema and exits 2 on an
error. Everything a command decides is decided in the modules beside
this one; what is here is the wording and the exit code.

``--roadmap`` is the entry point's, as for every group: it names the
store, and every command here reads or writes the store alone.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Sequence

from ..configuration import Configuration
from ..exits import EXIT_OK
from .checking import check
from .loading import board_ids, load_rfc_schema, load_rfcs, load_vocabulary
from .model import ERROR, WARNING, Finding, Records, Vocabulary
from .schema import RfcSchema

# Findings are an answer, not a failure, as for ``task check``: 1 stays
# "could not do the work".
EXIT_FINDINGS = 2


def add_group(groups) -> None:
    """Register this group and its commands on the top-level parser."""
    parser = groups.add_parser(
        "rfc",
        help="questions for the maintainer: one record each, its state, "
             "and who it waits for",
        description="Read every RFC in the store against the schema's "
                    "rfc section.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_check_command(commands)


def _run_check(arguments) -> int:
    configuration = arguments.configuration
    store = configuration.store
    schema = load_rfc_schema(store)
    records = load_rfcs(store, schema)
    vocabulary = load_vocabulary(store, schema)
    report_vocabulary(vocabulary, schema)
    findings = check(records, schema, vocabulary, board_ids(store))
    return report_check(configuration, records, findings)


def report_vocabulary(vocabulary: Vocabulary, schema: RfcSchema) -> None:
    """Say once, on stderr, which words are not compared, and why.

    One line for the whole run rather than a warning per RFC: a missing
    file is one fact about the store.
    """
    missing = [key for key in schema.vocabularies
               if not vocabulary.compares(key)]
    if not missing:
        return
    named = " and ".join(missing)
    if not vocabulary.present:
        said = f"{vocabulary.source} is not there"
    else:
        said = f"{vocabulary.source} declares no {named}"
    print(f"note: {said}; {named} are not compared", file=sys.stderr)


def report_check(configuration: Configuration, records: Records,
                 findings: Sequence[Finding]) -> int:
    """One line per finding, then the count; the exit code it means."""
    width = max(len(ERROR), len(WARNING))
    for finding in findings:
        named = configuration.relative(configuration.store / finding.path)
        print(f"{finding.severity.ljust(width)}  {named}: "
              f"{finding.message}")
    errors = sum(1 for finding in findings if finding.severity == ERROR)
    warnings = len(findings) - errors
    print(f"{counted(len(records.names), 'RFC', 'RFCs')} read: "
          f"{counted(errors, 'error', 'errors')}, "
          f"{counted(warnings, 'warning', 'warnings')}")
    return EXIT_FINDINGS if errors else EXIT_OK


def counted(count: int, singular: str, plural: str) -> str:
    """A count and its noun, so that "1 tasks" never reaches a user."""
    return f"{count} {singular if count == 1 else plural}"


def _add_check_command(commands) -> None:
    parser = commands.add_parser(
        "check",
        help="read every RFC against the schema; exit 2 on an error",
        description="Read every RFC header against the rfc section of "
                    "the store's schema.yml. A closed set broken, a key "
                    "missing or unknown, an option or a task named that "
                    "is not there, or accepted without an answer and "
                    "every required accept is an error, and exits 2. A "
                    "word outside rfcs/vocabulary.yml and fewer than 2 "
                    "or more than 4 options are warnings.",
    )
    parser.set_defaults(run=_run_check)
