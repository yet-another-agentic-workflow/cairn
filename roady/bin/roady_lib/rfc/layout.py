"""One RFC as the maintainer reads it: the same order every time.

The reader has little time, so the order is fixed and nothing is
decoration: the title, why it matters, the state and two counts, the
reviewers, one short section only when something needs attention, then
the options with the recommendation marked. Plain text and aligned
columns, no colour, nothing a terminal or a pasted chat could mangle.

The counts carry no id. Which tasks are blocked is what ``rfc path``
and the header are for; the maintainer deciding needs how many.

No text is cut. A long value runs past the column, and a value of
several lines — a reviewer's comment in their own words — keeps every
line, each continuing under the column it started in.

A function of the RFC and its findings: it reads nothing and prints
nothing.
"""

from __future__ import annotations

from typing import Sequence

from .checking import HUMAN, PENDING, accepted_without_human
from .model import Finding, Option, Reviewer, Rfc

ATTENTION = "Needs attention"
ACCEPTED_WITHOUT_HUMAN = "accepted without a human reviewer"
NOTHING = "none"
NOT_WRITTEN = "(not written)"

# Between two columns, and in front of a section's rows.
_GAP = "  "
_INDENT = "  "


def render(rfc: Rfc, errors: Sequence[Finding] = ()) -> str:
    """The whole layout, ending in a newline.

    Args:
        rfc: the RFC to show.
        errors: its error findings; each is listed under "Needs
            attention".
    """
    blocks = [_head(rfc), _reviewers(rfc.reviewers)]
    attention = _attention(rfc, errors)
    if attention:
        blocks.append(attention)
    blocks.append(_options(rfc))
    return "\n\n".join("\n".join(block) for block in blocks) + "\n"


def counts(rfc: Rfc) -> str:
    """``blocks N tasks · M related records``; no id in it."""
    related = len(dict.fromkeys((*rfc.tasks, *rfc.related)))
    return (f"blocks {counted(len(rfc.blocked), 'task', 'tasks')} · "
            f"{counted(related, 'related record', 'related records')}")


def counted(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def _head(rfc: Rfc) -> list[str]:
    width = max(len(rfc.id), len("why"))
    return [
        f"{rfc.id.ljust(width)}{_GAP}{rfc.title or NOT_WRITTEN}",
        *_continued(f"{'why'.ljust(width)}{_GAP}", rfc.why or NOT_WRITTEN),
        f"{rfc.state} · {counts(rfc)}",
    ]


def _reviewers(reviewers: Sequence[Reviewer]) -> list[str]:
    rows = [(f"{reviewer.perspective} ({reviewer.kind})", reviewer.role,
             " ".join(filter(None, (reviewer.verdict, reviewer.option,
                                    reviewer.date))),
             _said(reviewer))
            for reviewer in reviewers]
    return ["Reviewers", *(_table(rows) or [f"{_INDENT}{NOTHING}"])]


def _said(reviewer: Reviewer) -> str:
    """The last column: for a human's verdict who recorded it, then the
    comment, then how many earlier verdicts the row keeps.

    Who recorded it is quoted, so where a name with a comma in it ends
    is plain, and it sits in the column that may run long rather than
    widening the verdict's.
    """
    lines = []
    if (reviewer.kind == HUMAN and reviewer.verdict != PENDING
            and reviewer.recorded_by):
        lines.append(f"recorded by {_quoted(reviewer.recorded_by)}")
    if reviewer.comment:
        lines.append(reviewer.comment)
    if reviewer.history:
        count = counted(len(reviewer.history), "earlier verdict",
                        "earlier verdicts")
        lines.append(f"{count}; roady rfc signed lists every one")
    return "\n".join(lines)


def _quoted(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _attention(rfc: Rfc, errors: Sequence[Finding]) -> list[str]:
    items = [finding.message for finding in errors]
    if accepted_without_human(rfc):
        items.insert(0, ACCEPTED_WITHOUT_HUMAN)
    if not items:
        return []
    return [ATTENTION, *(f"{_INDENT}{item}" for item in items)]


def _options(rfc: Rfc) -> list[str]:
    if not rfc.options:
        return ["Options", f"{_INDENT}{NOTHING}"]
    labels = [_label(option, rfc) for option in rfc.options]
    width = max(len(label) for label in labels)
    lines = ["Options"]
    for label, option in zip(labels, rfc.options):
        lines.extend(_option(label.ljust(width), option))
    return lines


def _label(option: Option, rfc: Rfc) -> str:
    """The key, and what it is: recommended, chosen, or both."""
    marks = []
    if option.key == rfc.recommendation:
        marks.append("rec")
    if rfc.answer is not None and option.key == rfc.answer.chosen:
        marks.append("chosen")
    return f"{option.key} ({', '.join(marks)})" if marks else option.key


def _option(label: str, option: Option) -> list[str]:
    """The key and the summary on one line, gains and costs under it."""
    head = f"{_INDENT}{label}{_GAP}"
    under = " " * len(head)
    return [*_continued(head, option.summary),
            *_continued(f"{under}gains{_GAP}", option.gains),
            *_continued(f"{under}costs{_GAP}", option.costs)]


def _table(rows: Sequence[tuple[str, ...]]) -> list[str]:
    """Aligned columns; the last one may run over several lines."""
    if not rows:
        return []
    widths = [max(len(row[column]) for row in rows)
              for column in range(len(rows[0]) - 1)]
    lines = []
    for row in rows:
        cells = [cell.ljust(width) for cell, width in zip(row, widths)]
        head = f"{_INDENT}{_GAP.join(cells)}{_GAP}"
        lines.extend(line.rstrip() for line in _continued(head, row[-1]))
    return lines


def _continued(head: str, text: str) -> list[str]:
    """``head`` then the text's first line; every further line under it.

    Every line of the text is kept, so a comment of five lines prints
    as five.
    """
    parts = text.splitlines() or [""]
    under = " " * len(head)
    return [f"{head}{parts[0]}".rstrip(),
            *(f"{under}{part}".rstrip() for part in parts[1:])]
