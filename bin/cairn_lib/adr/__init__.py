"""The ``adr`` group: what binds this path, and what rests on this claim.

``doc/adr/`` and ``doc/principles/`` are one corpus under one schema, and
this group is the only thing that reads it as data. It answers the four
questions the frontmatter made answerable — which records bind a path,
what an edge points at in both directions, what rests on one claim, and
whether the graph is still well-formed — plus the index table the ADR
README keeps by hand.

Nothing here writes. Reverse edges are computed rather than stored, which
is what keeps them from disagreeing with the forward ones
(``doc/adr/00-RULES.md``), and the same holds for the roadmap end of
``derives_from``: the task carries the edge, and ``graph`` computes the
principle's side of it.
"""

from .errors import AdrError
from .loading import load_corpus, load_vocabulary
from .model import Claim, Corpus, Record, Reference

__all__ = [
    "AdrError",
    "Claim",
    "Corpus",
    "Record",
    "Reference",
    "load_corpus",
    "load_vocabulary",
]
