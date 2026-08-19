"""The ``friction`` group: what got in the way, not yet judged.

The inbox is one directory per project, outside every checkout, named by
``friction.store`` in ``.cairn/cairn.yml``. It holds one report per
activity that hit friction and one ledger remembering what a retro pass
has already decided.

Everything here reads. Reports are written by the agent that hit the
friction and the ledger by the pass that judged it, both by hand — the
format is ``doc/friction/00-RULES.md`` and the judgement is
``skills/workflow-retro.md``.
"""

from .errors import FrictionError
from .loading import load_inbox, store_of
from .model import Inbox, Ledger, Report

__all__ = [
    "FrictionError",
    "Inbox",
    "Ledger",
    "Report",
    "load_inbox",
    "store_of",
]
