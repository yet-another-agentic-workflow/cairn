"""The records as lines, and as the index table the ADR README keeps.

Two renderings of one corpus. The lines are for reading and grepping —
one record each, the same five fields in the same columns, so filtering
is ``grep`` and counting is ``awk``. The table is the one
``doc/adr/README.md`` carries by hand, printed to stdout for the
maintainer to paste: generating the file would make a documentation page
a build artefact and would break "nothing writes".

The Status column joins two fields that are no longer one. ``status``
says whether the decision stands, ``built`` whether the code does it
yet, and ``built_note`` names the part that does not — so the cell is
those three, in that order, and nothing else. A superseded record names
its successor instead, which is a reverse edge and is computed here.
"""

from __future__ import annotations

from .model import Corpus, Record

# The table the ADR index carries, as its first two lines.
TABLE_HEADER = ("| # | Decision | Area | Status |",
                "|---|---|---|---|")

# How the Status column says what ``built`` holds.
BUILT_WORDS = {"full": "built",
               "partial": "partly built",
               "none": "not built"}


def record_lines(corpus: Corpus) -> tuple[str, ...]:
    """One line per record: id, kind, area, status, built, title.

    Args:
        corpus: the loaded records.

    Returns:
        The lines in file order, decisions first, each padded so that
        the columns line up. A principle carries no ``built`` and shows
        ``-`` there, so every line has the same six fields.
    """
    records = corpus.ordered
    widths = _widths(records)
    return tuple(_line(record, widths) for record in records)


def index_table(corpus: Corpus) -> tuple[str, ...]:
    """The ADR index table, rendered from the frontmatter.

    Args:
        corpus: the loaded records. Principles are left out — the page
            this renders indexes the decisions, and the principles keep
            an index of their own.

    Returns:
        The header, the separator, and one row per decision in file
        order.
    """
    return (*TABLE_HEADER,
            *(_row(corpus, record) for record in corpus.decisions))


def _row(corpus: Corpus, record: Record) -> str:
    cells = (f"[{record.number}]({record.file_name})",
             _escaped(record.title),
             record.area.capitalize(),
             _status_cell(corpus, record))
    return f"| {' | '.join(cells)} |"


def _status_cell(corpus: Corpus, record: Record) -> str:
    """Whether it stands, whether it shipped, and what is missing."""
    successor = _successor(corpus, record)
    if successor is not None:
        return (f"Superseded by [{successor.number}]"
                f"({successor.file_name})")
    stands = record.status.capitalize()
    built = BUILT_WORDS.get(record.built or "")
    said = f"{stands}, {built}" if built else stands
    return f"{said}; {record.built_note}" if record.built_note else said


def _successor(corpus: Corpus, record: Record) -> Record | None:
    """The record superseding this one, which is a reverse edge.

    Answering ``None`` for a record nothing supersedes, whatever its
    status says: a ``superseded`` record with no successor is a
    ``check`` finding, and the table still has to render a cell.
    """
    for other in corpus.ordered:
        for reference in other.references("supersedes"):
            if reference.record_id.upper() == record.id.upper():
                return other
    return None


def _widths(records: tuple[Record, ...]) -> tuple[int, ...]:
    columns = ((record.id, record.kind, record.area, record.status)
               for record in records)
    return tuple(max(len(value) for value in column)
                 for column in zip(*columns)) or (0, 0, 0, 0)


def _line(record: Record, widths: tuple[int, ...]) -> str:
    return "  ".join((record.id.ljust(widths[0]),
                      record.kind.ljust(widths[1]),
                      record.area.ljust(widths[2]),
                      record.status.ljust(widths[3]),
                      (record.built or "-").ljust(7),
                      record.title))


def _escaped(text: str) -> str:
    """A cell that cannot end its own column."""
    return text.replace("|", r"\|")
