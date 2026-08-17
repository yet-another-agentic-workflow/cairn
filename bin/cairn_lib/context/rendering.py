"""The answer as a block a person reads, and as a payload a program does.

One rendering, not two. A `--full` mode was weighed and rejected: it
asks the agent to choose a density before it knows what is there, which
is the decision the command exists to take off it.

What the block elides is one thing and it is counted: a port list prints
its first glob and `, +2` for the rest. Everything else is printed —
every slice that matched, every record, every trap, every task — because
a filter that quietly dropped one would be the failure this whole group
is about (P001). The JSON carries the elided globs too.

The block names what to open rather than inlining it. A trap prints as
its heading and its page goes under `read next`; a decision prints as
its id and title, not its argument.
"""

from __future__ import annotations

import textwrap
from typing import Sequence

from ..adr.model import Record
from ..arch.model import ApprovedException, Slice, Trap
from .answer import Answer

# The label column every section hangs off, and the width the block
# stays inside — 80 columns, like the code that prints it.
_LABEL_WIDTH = 11
_WIDTH = 79

# What a wrapped column narrows to at worst. A path long enough to eat
# the line is printed whole and overflows; wrapping it to nothing would
# be worse than one long line.
_LEAST_WIDTH = 24


def lines(answers: Sequence[Answer]) -> list[str]:
    """The whole answer, one section per queried path."""
    written: list[str] = []
    for answer in answers:
        if written:
            written.append("")
        written.extend([answer.query, ""])
        written.extend(_slice_lines(answer))
        written.extend(_labelled("binds", _record_values(answer.records)
                                 or ["no record binds this path"]))
        written.extend(_labelled("traps", _trap_values(answer.traps)
                                 or ["none bind this path"]))
        written.extend(_labelled("tasks", _task_values(answer.tasks)
                                 or ["no task names this path"]))
        written.extend(_labelled("read next", list(answer.read_next)
                                 or ["nothing"]))
    return written


def payload(answers: Sequence[Answer]) -> dict:
    """The same sections, as JSON, each match saying what brought it in."""
    return {"paths": [_answer_payload(answer) for answer in answers]}


def _slice_lines(answer: Answer) -> list[str]:
    """The slice block, repeated for every slice the query reaches."""
    if not answer.slices:
        return _labelled("slice", [_unowned(answer)])
    written: list[str] = []
    for entry in answer.slices:
        written.extend(_labelled("slice", _wrapped(
            f"{entry.registry}/{entry.id}  ", entry.title)))
        written.extend(_labelled("may reach", _port_values(entry)))
        written.extend(_labelled("exceptions",
                                 _exception_values(
                                     entry.approved_exceptions)))
    return written


def _unowned(answer: Answer) -> str:
    """Why no slice came back, which is two different answers."""
    if answer.registry is None:
        return "outside every registry — no registry root covers this path"
    return (f"none — no slice of the {answer.registry.name} registry "
            f"owns this path")


def _port_values(entry: Slice) -> list[str]:
    """One line per edge: the slice reached, and what it goes through."""
    if not entry.may_depend_on:
        return ["nothing"]
    width = max(len(edge.slice_id) for edge in entry.may_depend_on) + 2
    return [f"{edge.slice_id.ljust(width)}{_ports(edge.via)}"
            for edge in entry.may_depend_on]


def _ports(via: Sequence[str]) -> str:
    """The first port, and how many more the edge names.

    The one elision in the block, and it is counted rather than
    silent — the JSON payload carries them all.
    """
    if not via:
        return "-"
    remaining = len(via) - 1
    return via[0] + (f", +{remaining}" if remaining else "")


def _exception_values(
        exceptions: Sequence[ApprovedException]) -> list[str]:
    """The count, then each tolerated import and where it is written."""
    if not exceptions:
        return ["none"]
    written: list[str] = []
    for index, entry in enumerate(exceptions):
        head = f"{len(exceptions)}  " if index == 0 else "   "
        written.append(f"{head}{entry.imported}")
        if entry.origin is not None:
            written.append(f"   from {entry.origin}")
    return written


def _record_values(records: Sequence[tuple[Record, tuple[str, ...]]]
                   ) -> list[str]:
    if not records:
        return []
    widths = _widths([(record.id, record.area, record.status)
                      for record, _ in records])
    written: list[str] = []
    for record, _ in records:
        written.extend(_wrapped(_columns((record.id, record.area,
                                          record.status), widths),
                                record.title))
    return written


def _trap_values(traps: Sequence[tuple[Trap, tuple[str, ...]]]
                 ) -> list[str]:
    """A trap prints as its heading; its page goes under read next."""
    written: list[str] = []
    for trap, _ in traps:
        written.extend(_wrapped("", trap.title or trap.path))
    return written


def _task_values(tasks) -> list[str]:
    if not tasks:
        return []
    widths = _widths([(touch.task.id, touch.task.status)
                      for touch in tasks])
    written: list[str] = []
    for touch in tasks:
        written.extend(_wrapped(_columns((touch.task.id,
                                          touch.task.status), widths),
                                touch.task.title))
    return written


def _widths(rows: Sequence[Sequence[str]]) -> list[int]:
    return [max(len(value) for value in column)
            for column in zip(*rows)]


def _columns(values: Sequence[str], widths: Sequence[int]) -> str:
    """The fixed columns of one row, each padded and two spaces apart."""
    return "".join(f"{value.ljust(width)}  "
                   for value, width in zip(values, widths))


def _wrapped(head: str, text: str) -> list[str]:
    """Fixed columns, then prose wrapped under its own column."""
    width = max(_WIDTH - _LABEL_WIDTH - len(head), _LEAST_WIDTH)
    written = textwrap.wrap(text, width=width) or [""]
    blank = " " * len(head)
    return [f"{head}{written[0]}",
            *(f"{blank}{line}" for line in written[1:])]


def _labelled(label: str, values: Sequence[str]) -> list[str]:
    """One label, and every value under it in the same column."""
    padded = label.ljust(_LABEL_WIDTH)
    blank = " " * _LABEL_WIDTH
    return [f"{padded}{values[0]}",
            *(f"{blank}{value}" for value in values[1:])]


def _answer_payload(answer: Answer) -> dict:
    return {
        "path": answer.query,
        "registry": None if answer.registry is None
                    else answer.registry.name,
        "slices": [_slice_payload(entry) for entry in answer.slices],
        "records": [{"id": record.id, "kind": record.kind,
                     "area": record.area, "status": record.status,
                     "title": record.title, "path": record.path,
                     "matched": list(globs)}
                    for record, globs in answer.records],
        "traps": [{"path": trap.path, "line": trap.line,
                   "title": trap.title, "link": trap.link,
                   "binds": list(trap.binds), "matched": list(globs)}
                  for trap, globs in answer.traps],
        "tasks": [{"id": touch.task.id, "status": touch.task.status,
                   "title": touch.task.title, "path": touch.task.path,
                   "matched": list(touch.matched)}
                  for touch in answer.tasks],
        "read_next": list(answer.read_next),
    }


def _slice_payload(entry: Slice) -> dict:
    return {
        "registry": entry.registry,
        "id": entry.id,
        "title": entry.title,
        "path": entry.path,
        "may_depend_on": [{"slice": edge.slice_id, "via": list(edge.via)}
                          for edge in entry.may_depend_on],
        "approved_exceptions": [{"import": one.imported,
                                 "from": one.origin}
                                for one in entry.approved_exceptions],
        "doc": list(entry.doc),
    }
