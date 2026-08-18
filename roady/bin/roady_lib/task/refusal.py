"""One reason a command will not act, and what a reader needs to fix it.

It gets a module of its own rather than sitting in the module that
first raised one, as ``TaskError`` does: ``accept`` and ``place`` both
answer with refusals, and neither is the other's owner.

A refusal is not an error. It says the repository is not in a state the
command will change, which is an answer — reported on stderr, and worth
its own exit code so that a script can tell it from "git is missing".
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Refusal:
    """One reason a command cannot do what it was asked, right now.

    ``details`` carries what a reader needs to fix it — the paths of an
    unclean tree, the flags that were not given — one line each, under
    the reason.
    """

    reason: str
    details: tuple[str, ...] = ()
