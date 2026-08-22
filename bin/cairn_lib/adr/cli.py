"""The ``adr`` group: five queries over the decisions and principles.

``for`` narrows the corpus to the records that bind a path, which is the
filter P001 says an agent should never compute for itself. ``graph``
prints an edge in both directions, and the tasks at the far end of
``derives_from`` — which cairn does not hold, and asks the configured
roadmap provider for. ``rests-on`` answers what would have to be re-read
if one claim turned out to be wrong. ``check`` is the guard the
pre-commit hook runs. ``list`` prints the records, and the index table
``doc/adr/README.md`` keeps by hand.

Every command takes ``--json``, and every command reads. The corpus is
loaded per command through ``_load``, so none of them can invent its own
idea of what a record is, and only ``graph`` asks the roadmap provider —
that is a second process reading 111 task metadata files, and ``for``
and ``check`` are the two that run often.

No command takes a corpus directory. The records are this repository's
own, ``for`` and ``check`` join them against the files this working tree
holds, and the rules being enforced are this repository's conventions.
"""

from __future__ import annotations

import json
import sys
import textwrap

from ..exits import EXIT_ERROR, EXIT_OK
from ..provider import deriving
from ..repository import present_files
from . import auditing, checking
from .auditing import Audit, Judged, load_ledger
from .claims import RestsOn, rests_on
from .errors import AdrError
from .graph import Graph, Link, graph_of
from .listing import index_table, record_lines
from .loading import load_corpus
from .model import Corpus, Record, reverse_name

# Findings are an answer, not a failure: 1 stays "could not be read".
EXIT_FINDINGS = 2

# How wide the label column in ``graph`` is, and how wide a claim is
# wrapped in ``rests-on``. Both sit inside 80 columns with their indent.
_LABEL_WIDTH = 16
_CLAIM_WIDTH = 74
# A verdict's summary, indented four, inside the same 80.
_SUMMARY_WIDTH = 76

__all__ = [
    "EXIT_ERROR",
    "EXIT_FINDINGS",
    "EXIT_OK",
    "AdrError",
    "add_group",
]


def add_group(groups) -> None:
    """Register this group and its commands on the top-level parser."""
    parser = groups.add_parser(
        "adr",
        help="what binds this path, and what rests on this claim",
        description="Read-only queries over doc/adr/ and "
                    "doc/principles/. Reverse edges are computed here "
                    "rather than written down. No record is ever "
                    "written.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_for_command(commands)
    _add_graph_command(commands)
    _add_rests_on_command(commands)
    _add_check_command(commands)
    _add_list_command(commands)
    _add_audit_command(commands)


def _load(arguments) -> Corpus:
    """Every command works on one loaded corpus; read it the same way."""
    return load_corpus(arguments.configuration)


def _run_for(arguments) -> int:
    corpus = _load(arguments)
    answers = [(query, corpus.binding(query))
               for query in arguments.path]
    if arguments.json:
        print(json.dumps({"paths": [_for_payload(query, found)
                                    for query, found in answers]},
                         indent=2))
    else:
        _print_lines(_for_lines(answers))
    _report_unreadable(corpus)
    return EXIT_OK


def _for_lines(answers) -> list[str]:
    lines: list[str] = []
    for query, found in answers:
        if lines:
            lines.append("")
        lines.append(query)
        if not found:
            lines.append("  no record binds")
            continue
        widths = [max(len(value) for value in column)
                  for column in zip(*((record.id, record.area,
                                       record.status)
                                      for record, _ in found))]
        lines.extend("  " + "  ".join(
            (record.id.ljust(widths[0]), record.area.ljust(widths[1]),
             record.status.ljust(widths[2]), record.title))
            for record, _ in found)
    return lines


def _for_payload(query: str, found) -> dict:
    return {
        "path": query,
        "records": [{**_record_payload(record), "matched": list(globs)}
                    for record, globs in found],
    }


def _run_graph(arguments) -> int:
    corpus = _load(arguments)
    record = _record(corpus, arguments.id)
    answer = deriving(arguments.configuration, record.id)
    graph = graph_of(corpus, record, answer.deriving)
    if arguments.json:
        print(json.dumps(_graph_payload(graph), indent=2))
    else:
        _print_lines(_graph_lines(graph))
    _report_unreadable(corpus)
    _warn(answer.warnings)
    return EXIT_OK


def _graph_lines(graph: Graph) -> list[str]:
    record = graph.record
    lines = [f"{record.id}  {record.title}", _described(record), ""]
    for kind in graph.forward:
        lines.extend(_edge_lines(kind, graph.forward[kind]))
        lines.extend(_edge_lines(reverse_name(kind),
                                 graph.reverse[kind]))
    lines.extend(_labelled("tasks", [f"{task.id}  {task.status}  "
                                     f"{task.title}"
                                     for task in graph.tasks]))
    return lines


def _edge_lines(label: str, links: tuple[Link, ...]) -> list[str]:
    return _labelled(label, [_link_text(link) for link in links])


def _link_text(link: Link) -> str:
    title = link.title or "(no such record)"
    return f"{link.reference}  {title}"


def _labelled(label: str, values: list[str]) -> list[str]:
    """One label, and every value under it in the same column."""
    padded = label.ljust(_LABEL_WIDTH)
    if not values:
        return [f"{padded}-"]
    blank = " " * _LABEL_WIDTH
    return [f"{padded}{values[0]}",
            *(f"{blank}{value}" for value in values[1:])]


def _graph_payload(graph: Graph) -> dict:
    return {
        **_record_payload(graph.record),
        "forward": {kind: [_link_payload(link) for link in links]
                    for kind, links in graph.forward.items()},
        "reverse": {reverse_name(kind).replace(" ", "_"):
                    [_link_payload(link) for link in links]
                    for kind, links in graph.reverse.items()},
        "tasks": [{"id": task.id, "status": task.status,
                   "title": task.title} for task in graph.tasks],
    }


def _link_payload(link: Link) -> dict:
    return {"id": link.record_id, "claim": link.claim_id,
            "title": link.title}


def _run_rests_on(arguments) -> int:
    corpus = _load(arguments)
    answer = rests_on(corpus, arguments.reference)
    if arguments.json:
        print(json.dumps(_claim_payload(answer), indent=2))
    else:
        _print_lines(_rests_on_lines(answer))
    _report_unreadable(corpus)
    return EXIT_OK


def _rests_on_lines(answer: RestsOn) -> list[str]:
    claim = answer.claim
    lines = [f"{answer.reference}  {claim.kind}",
             textwrap.fill(claim.claim, width=_CLAIM_WIDTH,
                           initial_indent="  ",
                           subsequent_indent="  ")]
    if claim.evidence:
        lines.append(f"  evidence: {claim.evidence}")
    if claim.owner:
        lines.append(f"  owner: {claim.owner}")
    lines.append("")
    lines.extend(_labelled("by edge", [f"{edge.record_id}  {edge.edge}"
                                       f"  {edge.title}"
                                       for edge in answer.edges]))
    lines.extend(_labelled("in prose",
                           [f"{mention.path}:{mention.line}  "
                            f"{mention.text}"
                            for mention in answer.prose]))
    return lines


def _claim_payload(answer: RestsOn) -> dict:
    claim = answer.claim
    return {
        "reference": answer.reference,
        "record": answer.record.id,
        "claim": {"id": claim.id, "kind": claim.kind,
                  "claim": claim.claim, "evidence": claim.evidence,
                  "owner": claim.owner},
        "edges": [{"id": edge.record_id, "edge": edge.edge,
                   "title": edge.title} for edge in answer.edges],
        "prose": [{"id": mention.record_id, "path": mention.path,
                   "line": mention.line, "text": mention.text}
                  for mention in answer.prose],
    }


def _run_check(arguments) -> int:
    corpus = _load(arguments)
    present = tuple(path.as_posix() for path in
                    present_files(arguments.configuration.root))
    findings = checking.check(corpus, present)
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
    buffered when they are redirected into one file and advice above
    the findings it is about reads as a different message.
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
          f"record format is doc/adr/schema.yml and the rules for "
          f"changing one are doc/adr/00-RULES.md.", file=sys.stderr)


def _run_audit(arguments) -> int:
    corpus = _load(arguments)
    ledger = load_ledger(arguments.configuration.adr_audit_ledger)
    answer = auditing.audit(corpus, ledger)
    if arguments.json:
        print(json.dumps(_audit_payload(arguments, answer), indent=2))
    else:
        _print_lines(_audit_lines(arguments, answer))
    _report_unreadable(corpus)
    return EXIT_OK


def _audit_lines(arguments, answer: Audit) -> list[str]:
    """The summary, then each list that has anything in it.

    Counts first and always, including the zeroes: they are what says
    whether a pass has run at all, and a reader cannot tell an empty
    section from an absent one.
    """
    ledger = arguments.configuration.relative(answer.ledger.path)
    held = "" if answer.ledger.exists else " (no ledger yet)"
    lines = [
        f"{_counted(len(answer.records), 'record')}, "
        f"scope {answer.scope}",
        f"{len(answer.judged)} verdicts: {len(answer.current)} current, "
        f"{len(answer.stale)} stale; "
        f"{_counted(len(answer.unread), 'record')} no pass has read",
        f"ledger: {ledger}{held}",
    ]
    lines.extend(_verdict_block("current", answer.current))
    lines.extend(_verdict_block("stale", answer.stale, reason=True))
    if answer.unread:
        lines.append("")
        lines.append("never read")
        lines.extend(f"  {record.id:<10}{record.title}"
                     for record in answer.unread)
    return lines


def _verdict_block(heading: str, entries: tuple[Judged, ...],
                   reason: bool = False) -> list[str]:
    """One heading and one pair of lines per verdict, or nothing."""
    if not entries:
        return []
    lines = ["", heading]
    for entry in entries:
        verdict = entry.verdict
        names = " ".join(verdict.records)
        trailer = f"  {entry.reason}" if reason else ""
        lines.append(f"  {verdict.kind:<15}{names}{trailer}")
        if verdict.summary:
            lines.append(textwrap.fill(verdict.summary,
                                       width=_SUMMARY_WIDTH,
                                       initial_indent="    ",
                                       subsequent_indent="    "))
    return lines


def _counted(number: int, noun: str) -> str:
    """``3 records``, and ``1 record``."""
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _audit_payload(arguments, answer: Audit) -> dict:
    configuration = arguments.configuration
    unread = {record.id for record in answer.unread}
    return {
        "scope": answer.scope,
        "ledger": configuration.relative(answer.ledger.path),
        "records": [{**_record_payload(record),
                     "hash": answer.hashes[record.id],
                     "read": record.id not in unread}
                    for record in answer.records],
        "verdicts": [_judged_payload(entry) for entry in answer.judged],
        "unread": [record.id for record in answer.unread],
    }


def _judged_payload(entry: Judged) -> dict:
    verdict = entry.verdict
    return {"id": verdict.id, "kind": verdict.kind,
            "records": list(verdict.records),
            "claims": list(verdict.claims),
            "summary": verdict.summary, "judged": verdict.judged,
            "current": entry.is_current, "moved": list(entry.moved),
            "missing": list(entry.missing)}


def _run_list(arguments) -> int:
    corpus = _load(arguments)
    if arguments.json:
        print(json.dumps({"records": [_record_payload(record, full=True)
                                      for record in corpus.ordered]},
                         indent=2))
    elif arguments.table:
        _print_lines(list(index_table(corpus)))
    else:
        _print_lines(list(record_lines(corpus)))
    _report_unreadable(corpus)
    return EXIT_OK


def _record_payload(record: Record, full: bool = False) -> dict:
    payload = {"id": record.id, "kind": record.kind,
               "title": record.title, "area": record.area,
               "status": record.status, "built": record.built,
               "path": record.path}
    if not full:
        return payload
    return {**payload, "built_note": record.built_note,
            "decided": record.decided, "revised": list(record.revised),
            "binds": list(record.binds), "detail": list(record.detail),
            "rationale": [{"id": claim.id, "kind": claim.kind,
                           "claim": claim.claim,
                           "evidence": claim.evidence,
                           "owner": claim.owner}
                          for claim in record.rationale],
            "alternatives": [{"name": entry.name,
                              "rejected_because": entry.rejected_because}
                             for entry in record.alternatives],
            "edges": {kind: [str(reference) for reference in references]
                      for kind, references in record.edges.items()}}


def _record(corpus: Corpus, record_id: str) -> Record:
    found = corpus.record(record_id)
    if found is None:
        raise AdrError(f"no record with id '{record_id}'; "
                       f"'bin/cairn adr list' names every one")
    return found


def _described(record: Record) -> str:
    """The one line under the title: what kind of record this is."""
    parts = [record.kind, record.area, record.status]
    if record.built:
        parts.append(f"built {record.built}")
    return ", ".join(parts)


def _print_lines(lines: list[str]) -> None:
    for line in lines:
        print(line)


def _report_unreadable(corpus: Corpus) -> None:
    """A file that could not be read is a warning, never a lost answer.

    It goes to stderr so that stdout stays parsable, and ``check`` is
    what turns the same thing into a finding.
    """
    for entry in corpus.unreadable:
        print(f"warning: {entry.path}: {entry.reason}", file=sys.stderr)


def _warn(warnings) -> None:
    """What the roadmap provider could not answer, on stderr.

    The edges this command computed itself are printed either way: a
    missing neighbour costs one section, never the answer.
    """
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)


def _add_for_command(commands) -> None:
    parser = commands.add_parser(
        "for",
        help="the records whose binds globs cover these paths",
        description="Name the records that bind a file or a directory. "
                    "The query does not have to exist: asking about a "
                    "file you are adding is the main case. It "
                    "over-returns rather than miss one.",
    )
    parser.add_argument(
        "path", nargs="+",
        help="repo-relative files or directories, one section each",
    )
    _add_json_option(parser)
    parser.set_defaults(run=_run_for)


def _add_graph_command(commands) -> None:
    parser = commands.add_parser(
        "graph",
        help="one record's edges, forward and reverse",
        description="Print what this record refines, depends on, "
                    "supersedes and derives from, what does each of "
                    "those to it, and the roadmap tasks deriving from "
                    "it. Reverse edges are computed, never stored.",
    )
    parser.add_argument(
        "id", help="a record id, in any case: ADR-0012, p001",
    )
    _add_json_option(parser)
    parser.set_defaults(run=_run_graph)


def _add_rests_on_command(commands) -> None:
    parser = commands.add_parser(
        "rests-on",
        help="what references one claim, by edge and in prose",
        description="Take a claim reference and report everything "
                    "built on it, so that invalidating a measurement "
                    "finds what has to be re-read. Typed edges and "
                    "prose mentions are kept apart.",
    )
    parser.add_argument(
        "reference", help="a claim, as an edge writes it: ADR-0001#r1",
    )
    _add_json_option(parser)
    parser.set_defaults(run=_run_rests_on)


def _add_check_command(commands) -> None:
    parser = commands.add_parser(
        "check",
        help="report dangling references, cycles, a superseded record "
             "still leaned on, a missing field and an unknown claim "
             "kind",
        description="Read every record against doc/adr/schema.yml and "
                    "doc/areas.yml, and report what is broken. The "
                    "pre-commit hook runs this after 'task check'.",
    )
    _add_json_option(parser)
    parser.set_defaults(run=_run_check)


def _add_audit_command(commands) -> None:
    parser = commands.add_parser(
        "audit",
        help="what a semantic pass would judge, and what it already has",
        description="Report every record the audit hands over, which "
                    "recorded verdicts still describe the records they "
                    "were made about, and which records no pass has "
                    "read. Judging is skills/adr-audit.md's; this "
                    "writes nothing, the ledger included.",
    )
    _add_json_option(parser)
    parser.set_defaults(run=_run_audit)


def _add_list_command(commands) -> None:
    parser = commands.add_parser(
        "list",
        help="every record as a line, or the ADR index table",
        description="One line per record by default. --table renders "
                    "the table doc/adr/README.md keeps by hand, to "
                    "stdout, for the maintainer to paste; nothing here "
                    "writes that file.",
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        "--table", action="store_true",
        help="print the ADR index table instead of the lines",
    )
    output.add_argument(
        "--json", action="store_true",
        help="print every record's whole frontmatter as JSON",
    )
    parser.set_defaults(run=_run_list)


def _add_json_option(parser) -> None:
    """Every command answers a machine as well as a person."""
    parser.add_argument(
        "--json", action="store_true",
        help="print the answer as JSON",
    )
