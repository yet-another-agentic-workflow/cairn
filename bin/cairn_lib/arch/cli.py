"""The ``arch`` group: the guard, and the count behind it.

``check`` reads both registries against the schema they share and
reports what has stopped being true — a field the schema does not allow,
two slices owning one path, a path no slice owns, a port that no longer
exists, an import crossing a boundary the registry does not permit. It
reads the traps in the same pass, because a trap is a binding over paths
like the rest and the failure is the same one: a record that has stopped
describing what is there. The pre-commit hook runs it after ``adr
check``.

``usage`` answers the question the guard cannot: how heavily each
permitted port is actually gone through. That is what says whether
forbidding one would cost a line or thirty, and it is a different
question from "is anything broken?", which is why it is a row of its own
rather than a flag on the check.

Both read the same scan. Two scans of one repository is how two answers
about it start to disagree.

No command takes a registry directory. The registries are this
repository's own, the check joins them against the files this working
tree holds, and the rules being enforced are this repository's
conventions — the same reason ``cairn adr`` takes no corpus.
"""

from __future__ import annotations

import json
import sys

from ..exits import EXIT_ERROR, EXIT_OK
from ..repository import present_files
from . import checking, imports, ports
from .errors import ArchError
from .loading import load_architecture
from .model import Architecture, Crossing, Slice

# Findings are an answer, not a failure: 1 stays "could not be read".
EXIT_FINDINGS = 2

# How wide a usage label is before its count. Wide enough for the
# longest port this repository declares, so the counts line up in one
# column and a zero is findable by eye.
_LABEL = 62

__all__ = [
    "EXIT_ERROR",
    "EXIT_FINDINGS",
    "EXIT_OK",
    "ArchError",
    "add_group",
]


def add_group(groups) -> None:
    """Register this group and its commands on the top-level parser."""
    parser = groups.add_parser(
        "arch",
        help="whether the slice registries still describe the code",
        description="Read-only queries over the slice registries the "
                    "project's slice schema declares under 'registries:' "
                    "— architecture.slices in .cairn/cairn.yml, "
                    "doc/architecture/slices/schema.yml unless it says "
                    "otherwise. Nothing here writes.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_check_command(commands)
    _add_usage_command(commands)


def _load(arguments) -> tuple[tuple[str, ...], Architecture]:
    """What both commands start from: the present paths and the model."""
    configuration = arguments.configuration
    present = tuple(path.as_posix()
                    for path in present_files(configuration.root))
    return present, load_architecture(configuration, present)


def _run_check(arguments) -> int:
    present, architecture = _load(arguments)
    findings = checking.check(architecture, present)
    if arguments.json:
        print(json.dumps({"findings": [{"path": finding.path,
                                        "rule": finding.rule,
                                        "message": finding.message,
                                        "severity": finding.severity}
                                       for finding in findings]},
                         indent=2))
    else:
        _print_findings(findings)
    if not checking.errors(findings):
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


def _run_usage(arguments) -> int:
    present, architecture = _load(arguments)
    document = _usage(architecture, frozenset(present))
    if arguments.json:
        print(json.dumps(document, indent=2))
    else:
        _print_usage(document)
    return EXIT_OK


def _usage(architecture: Architecture, present: frozenset[str]) -> dict:
    """Every declared port, and the imports that go through it.

    The same scan and the same join ``check`` reads, so the two cannot
    disagree about how many imports cross a boundary. An import covered
    by an ``approved_exception`` goes through no port and is counted
    here by neither; ``check`` is what reports on those.
    """
    written: dict[tuple[str, str], list[Crossing]] = {}
    for crossing in imports.crossings(architecture, present):
        written.setdefault((crossing.registry, crossing.source),
                           []).append(crossing)
    registries = [
        {"name": registry.name,
         "edges": [edge
                   for entry in architecture.within(registry.name)
                   for edge in _slice_usage(architecture, entry,
                                            written.get(entry.key, ()),
                                            present)]}
        for registry in architecture.registries
    ]
    return {"registries": registries, "totals": _totals(registries)}


def _slice_usage(architecture: Architecture, entry: Slice,
                 crossings: list[Crossing],
                 present: frozenset[str]) -> list[dict]:
    """One slice's edges, each with the imports written through it."""
    surface = ports.surface(architecture, entry, present)
    through: dict[ports.Port, list[Crossing]] = {}
    for crossing in crossings:
        for port in surface.covering(crossing):
            through.setdefault(port, []).append(crossing)
    return [_edge_usage(entry, dependency.slice_id, dependency.via,
                        through)
            for dependency in entry.may_depend_on]


def _edge_usage(entry: Slice, target: str, via: tuple[str, ...],
                through: dict[ports.Port, list[Crossing]]) -> dict:
    """One edge: its ports, and how many imports the edge carries.

    The edge's own count is the distinct imports, not the sum of its
    ports': two globs may overlap, and one import through both is still
    one import.
    """
    used = [through.get(ports.Port(target, written), [])
            for written in via]
    carried = {crossing.location for row in used for crossing in row}
    return {"slice": entry.id, "target": target,
            "imports": len(carried),
            "via": [{"port": written, "imports": len(row),
                     "files": sorted({crossing.path for crossing in row})}
                    for written, row in zip(via, used)]}


def _totals(registries: list[dict]) -> dict:
    """What the whole answer comes to, which is what a reader keeps."""
    edges = [edge for registry in registries
             for edge in registry["edges"]]
    return {"edges": len(edges),
            "via": sum(len(edge["via"]) for edge in edges),
            "imports": sum(edge["imports"] for edge in edges),
            "unused": sum(1 for edge in edges for port in edge["via"]
                          if not port["imports"])}


def _print_usage(document: dict) -> None:
    """One registry per block, one line per edge, per port and per file."""
    for registry in document["registries"]:
        print(registry["name"])
        for edge in registry["edges"]:
            print(_counted(f"  {edge['slice']} → {edge['target']}",
                           edge["imports"]))
            for port in edge["via"]:
                print(_counted(f"    {port['port']}", port["imports"]))
                for path in port["files"]:
                    print(f"      {path}")
        print()
    print(_summary(document["totals"]))


def _counted(label: str, count: int) -> str:
    """One row: what it is, what it carries, and whether that is none."""
    unused = "  unused" if not count else ""
    return f"{label:<{_LABEL}}{count:>4}{unused}"


def _summary(totals: dict) -> str:
    plural = "" if totals["unused"] == 1 else "s"
    unused = (f"{totals['unused']} unused port{plural}"
              if totals["unused"] else "nothing unused")
    return (f"{totals['edges']} edges, {totals['via']} vias, "
            f"{totals['imports']} imports through them; {unused}")


def _add_check_command(commands) -> None:
    parser = commands.add_parser(
        "check",
        help="report an unknown or missing field, two slices owning one "
             "path, a path no slice owns, a port that names nothing, an "
             "exception with no reason, and an import crossing a "
             "boundary the registry does not permit",
        description="Read every slice against "
                    "doc/architecture/slices/schema.yml, join it against "
                    "the working tree, and compare may_depend_on "
                    "against the imports written under each slice's "
                    "owns. The pre-commit hook runs this after "
                    "'adr check'. A "
                    "notice prints and leaves the exit code alone.",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the answer as JSON",
    )
    parser.set_defaults(run=_run_check)


def _add_usage_command(commands) -> None:
    parser = commands.add_parser(
        "usage",
        help="how many imports go through each declared port, and which "
             "files write them",
        description="Count the imports crossing each may_depend_on edge "
                    "and each via, from the same scan 'check' reads. It "
                    "reports rather than judges: nothing here is a "
                    "finding and the exit code is always 0.",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the answer as JSON",
    )
    parser.set_defaults(run=_run_usage)
