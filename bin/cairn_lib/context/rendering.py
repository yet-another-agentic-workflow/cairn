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

**Several paths are one block, not one each.** Paths asked together are
usually neighbours, and a block per path printed the same slice, reach,
records and pages once per path — twelve files of one slice came to 30
KB. Each item is printed once; one that only some of the paths have
names them by their number in the header. Grouping paths whose answers
were identical was weighed and rejected: traps differ per file, so
nothing would have collapsed. The JSON stays one entry per path — a
program does not pay for repetition, and it is a contract.
"""

from __future__ import annotations

import textwrap
from pathlib import Path
from typing import Mapping, Sequence

from ..arch.model import ApprovedException, Slice
from .answer import Answer
from .query import Placed

# The label column every section hangs off, and the width the block
# stays inside — 80 columns, like the code that prints it.
_LABEL_WIDTH = 11
_WIDTH = 79

# What a wrapped column narrows to at worst. A path long enough to eat
# the line is printed whole and overflows; wrapping it to nothing would
# be worse than one long line.
_LEAST_WIDTH = 24

# The shortest run of consecutive path numbers written as a range.
_LEAST_RUN = 3

# One item and the numbers of the queried paths that have it; and the
# same, once it is written as the lines a section prints.
_Held = tuple[object, tuple[int, ...]]
_Row = tuple[list[str], tuple[int, ...]]


def lines(answers: Sequence[Answer],
          placed: Sequence[Placed] = ()) -> list[str]:
    """The whole answer: one block, whatever the number of paths.

    Args:
        answers: one per distinct path, in the order asked.
        placed: the paths as typed, for the root's file a relative path
            passed over; each is noted under the path it was answered
            as.
    """
    total = len(answers)
    records = _gathered(answers, lambda found: found.records,
                        lambda found: found[0].id)
    traps = _gathered(answers, lambda found: found.traps,
                      lambda found: (found[0].path, found[0].line))
    tasks = _gathered(answers, lambda found: found.tasks,
                      lambda found: found.id)
    pages = _gathered(answers, lambda found: found.read_next,
                      lambda found: found)
    return [
        *_header(answers, _passed_over(placed)),
        *_slice_lines(answers),
        *_section("binds", _record_values(records), total,
                  "no record binds this path"),
        *_section("traps", _trap_values(traps), total,
                  "none bind this path"),
        *_section("tasks", _task_values(tasks), total,
                  "no task names this path"),
        *_section("read next", [([page], paths) for page, paths in pages],
                  total, "nothing"),
    ]


def payload(answers: Sequence[Answer]) -> dict:
    """The same sections, as JSON, each match saying what brought it in."""
    return {"paths": [_answer_payload(answer) for answer in answers]}


def _header(answers: Sequence[Answer],
            notes: Mapping[str, Sequence[str]]) -> list[str]:
    """The path asked about, or every path, numbered for the items.

    A path's notes go under it, where a reader checking which file was
    answered is already looking — not on stderr, which an agent reading
    the answer may never see.
    """
    if len(answers) == 1:
        query = answers[0].query
        return [query, *_noted(notes.get(query, ()), ""), ""]
    width = len(str(len(answers)))
    written: list[str] = []
    for number, answer in enumerate(answers, start=1):
        written.append(f"{str(number).rjust(width)}  {answer.query}")
        written.extend(_noted(notes.get(answer.query, ()),
                              " " * (width + 2)))
    return [*written, ""]


def _passed_over(placed: Sequence[Placed]) -> dict[str, list[str]]:
    """For each path answered, the root's files its spellings passed over.

    Two spellings of one path may pass over the same file; it is noted
    once, under the first spelling — the note names the file, and a
    second spelling of it says nothing new.
    """
    notes: dict[str, list[str]] = {}
    noted: set[tuple[str, Path]] = set()
    for query in placed:
        if query.passed_over is None:
            continue
        if (query.form, query.passed_over) in noted:
            continue
        noted.add((query.form, query.passed_over))
        notes.setdefault(query.form, []).append(
            f"also: {query.typed} from the root is {query.passed_over};"
            f" give an absolute path for that one")
    return notes


def _noted(notes: Sequence[str], indent: str) -> list[str]:
    """Each note wrapped within the block, hanging under its first word."""
    return [line for note in notes for line in textwrap.wrap(
        note, width=_WIDTH, initial_indent=indent,
        subsequent_indent=indent + " " * len("also: "),
        break_long_words=False, break_on_hyphens=False)]


def _gathered(answers: Sequence[Answer], items_of, key_of) -> list[_Held]:
    """Every item any path has, once, with the numbers of those it has.

    In the order the paths were asked and, within one, the order its
    answer holds them, so one path keeps the order it always had.
    """
    held: dict = {}
    for number, answer in enumerate(answers, start=1):
        for item in items_of(answer):
            key = key_of(item)
            if key not in held:
                held[key] = (item, [])
            held[key][1].append(number)
    return [(item, tuple(numbers)) for item, numbers in held.values()]


def _section(label: str, rows: list[_Row], total: int,
             none: str) -> list[str]:
    """One labelled section: its rows, then the paths that have none.

    A row every path shares is printed as it always was; one that only
    some paths have says which, and so does the "none" line for the
    paths nothing matched — every path gets an answer in every section.
    """
    having = {number for _, numbers in rows for number in numbers}
    lacking = tuple(number for number in range(1, total + 1)
                    if number not in having)
    if lacking:
        rows = [*rows, ([none], lacking)]
    return _labelled(label, [value for values, numbers in rows
                             for value in (*values,
                                           *_naming(numbers, total))])


def _naming(numbers: Sequence[int], total: int) -> list[str]:
    """The paths a row is about, unless it is about all of them.

    Wrapped inside the value column, the numbers continuing under the
    first one: thirty paths of one slice and one elsewhere put the
    slice's 29 numbers on one line, past the width the block keeps.
    """
    if len(numbers) == total:
        return []
    return textwrap.wrap(f"for {', '.join(_runs(numbers))}",
                         width=_WIDTH - _LABEL_WIDTH,
                         subsequent_indent=" " * len("for "),
                         break_long_words=False, break_on_hyphens=False)


def _runs(numbers: Sequence[int]) -> list[str]:
    """The numbers, a run of three or more written as its two ends.

    ``1, 3–5``: a range is shorter than what it stands for only from
    three on, and two numbers read faster as themselves.
    """
    runs: list[list[int]] = []
    for number in numbers:
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    written: list[str] = []
    for run in runs:
        if len(run) >= _LEAST_RUN:
            written.append(f"{run[0]}–{run[-1]}")
        else:
            written.extend(str(number) for number in run)
    return written


def _slice_lines(answers: Sequence[Answer]) -> list[str]:
    """Every slice reached, with its reach, then what reached none."""
    total = len(answers)
    written: list[str] = []
    for entry, numbers in _gathered(answers, lambda found: found.slices,
                                    lambda found: (found.registry,
                                                   found.id)):
        written.extend(_labelled("slice", [
            *_wrapped(f"{entry.registry}/{entry.id}  ", entry.title),
            *_naming(numbers, total)]))
        written.extend(_labelled("may reach", _port_values(entry)))
        written.extend(_labelled("exceptions",
                                 _exception_values(
                                     entry.approved_exceptions)))
    unowned = _gathered(answers,
                        lambda found: () if found.slices
                        else (_unowned(found),),
                        lambda found: found)
    for message, numbers in unowned:
        written.extend(_labelled("slice",
                                 [message, *_naming(numbers, total)]))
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


def _record_values(records: Sequence[_Held]) -> list[_Row]:
    """One row per record, its columns as wide as the widest of them."""
    if not records:
        return []
    widths = _widths([(record.id, record.area, record.status)
                      for (record, _), _ in records])
    return [(_wrapped(_columns((record.id, record.area, record.status),
                               widths), record.title), numbers)
            for (record, _), numbers in records]


def _trap_values(traps: Sequence[_Held]) -> list[_Row]:
    """A trap prints as its heading; its page goes under read next."""
    return [(_wrapped("", trap.title or trap.path), numbers)
            for (trap, _), numbers in traps]


def _task_values(tasks: Sequence[_Held]) -> list[_Row]:
    if not tasks:
        return []
    widths = _widths([(touch.id, touch.status) for touch, _ in tasks])
    return [(_wrapped(_columns((touch.id, touch.status), widths),
                      touch.title), numbers)
            for touch, numbers in tasks]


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
        "tasks": [{"id": touch.id, "status": touch.status,
                   "title": touch.title, "path": touch.path,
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
