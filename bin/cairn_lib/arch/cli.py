"""The ``arch`` group: one query, and it is the guard.

``check`` reads both registries against the schema they share and
reports what has stopped being true — a field the schema does not allow,
two slices owning one path, a path no slice owns, a port that no longer
exists. It reads the traps in the same pass, because a trap is a
binding over paths like the rest and the failure is the same one: a
record that has stopped describing what is there. The pre-commit hook
runs it after ``adr check``.

It reads no imports. Comparing `may_depend_on` against the imports that
actually exist is `F070`, and doing it here would remove that task's
reason to exist along with its baseline-or-repair decision.

No command takes a registry directory. The registries are this
repository's own, the check joins them against what git tracks here, and
the rules being enforced are this repository's conventions — the same
reason ``cairn adr`` takes no corpus.
"""

from __future__ import annotations

import json
import sys

from ..exits import EXIT_ERROR, EXIT_OK
from ..repository import REPOSITORY_ROOT, tracked_files
from . import checking
from .errors import ArchError
from .loading import load_architecture

# Findings are an answer, not a failure: 1 stays "could not be read".
EXIT_FINDINGS = 2

__all__ = [
    "EXIT_ERROR",
    "EXIT_FINDINGS",
    "EXIT_OK",
    "ArchError",
    "add_group",
]


def add_group(groups) -> None:
    """Register this group and its command on the top-level parser."""
    parser = groups.add_parser(
        "arch",
        help="whether the slice registries still describe the code",
        description="Read-only queries over frontend/doc/slices/ and "
                    "backend/doc/slices/, against the schema they share "
                    "in doc/architecture/slices/. Nothing here writes.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_check_command(commands)


def _run_check(arguments) -> int:
    tracked = tuple(path.as_posix()
                    for path in tracked_files(REPOSITORY_ROOT))
    architecture = load_architecture(REPOSITORY_ROOT, tracked)
    findings = checking.check(architecture, tracked)
    if arguments.json:
        print(json.dumps({"findings": [{"path": finding.path,
                                        "rule": finding.rule,
                                        "message": finding.message}
                                       for finding in findings]},
                         indent=2))
    else:
        _print_findings(findings)
    if not findings:
        return EXIT_OK
    return EXIT_FINDINGS


def _print_findings(findings: tuple[checking.Finding, ...]) -> None:
    """Findings are the answer, so stdout stays one finding per line.

    Flushed before the advice, because the two streams are block
    buffered when they are redirected into one file, and advice printed
    above the findings it is about reads as a different message.
    """
    if not findings:
        print("no findings")
        return
    for finding in findings:
        print(finding)
    sys.stdout.flush()
    rules = sorted({finding.rule for finding in findings})
    plural = "" if len(findings) == 1 else "s"
    print(f"{len(findings)} finding{plural} ({', '.join(rules)}). The "
          f"slice format is doc/architecture/slices/schema.yml, and each "
          f"registry's README says how its component is cut.",
          file=sys.stderr)


def _add_check_command(commands) -> None:
    parser = commands.add_parser(
        "check",
        help="report an unknown or missing field, two slices owning one "
             "path, a path no slice owns, a port that names nothing, and "
             "an exception with no reason",
        description="Read every slice against "
                    "doc/architecture/slices/schema.yml and join it "
                    "against what git tracks. The pre-commit hook runs "
                    "this after 'adr check'. It does not read imports; "
                    "that is F070.",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the answer as JSON",
    )
    parser.set_defaults(run=_run_check)
