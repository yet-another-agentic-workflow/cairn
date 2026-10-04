"""Moving an RFC to a state, and committing that in the store.

The moves are the schema's ``rfc: flow: moves:`` — the maintainer's RFC
process, written down once — and a move it does not list is refused.
A move to the state the RFC already has is always allowed: it is how
an edit to the RFC's files is committed.

A move is refused, too, when the RFC would break a rule after it: the
checker's error findings are the one rule set, so ``accepted`` without
an answer, or without a required reviewer's accept, refuses here
through the same path that makes ``rfc check`` exit 2.

``plan`` and ``refusals`` decide and touch nothing; ``perform`` is the
only writer: one line edit, then one pathspec commit of the RFC's
directory. A refusal writes nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from ..configuration import Identity
from ..task.fields import set_field
from ..task.refusal import Refusal
from ..task.transition import titled_message
from .checking import check, errors_in
from .model import Records, Rfc, Vocabulary
from .schema import META_FILE, RfcSchema
from .writing import commit_rfc

# The header key a move writes.
STATE_FIELD = "state"


@dataclass(frozen=True)
class Move:
    """One RFC moving to a state. ``directory`` is store-relative."""

    rfc_id: str
    title: str
    previous: str
    state: str
    directory: str

    @property
    def changes_state(self) -> bool:
        return self.previous != self.state


def plan(rfc: Rfc, state: str) -> Move:
    """What moving ``rfc`` to ``state`` would do. Nothing is written."""
    return Move(rfc.id, rfc.title, rfc.state, state, rfc.path)


def refusals(records: Records, rfc: Rfc, state: str, schema: RfcSchema,
             vocabulary: Vocabulary,
             board: frozenset[str]) -> tuple[Refusal, ...]:
    """Why this move cannot be made, or nothing when it can.

    The flow first, since a move it does not list needs no further
    reading; then the RFC as it would be after the move, read by the
    checker.
    """
    refused = _flow_refusal(rfc, state, schema)
    if refused is not None:
        return (refused,)
    errors = errors_after(records, rfc, state, schema, vocabulary, board)
    if not errors:
        return ()
    return (Refusal(
        f"{rfc.id} would be {state} with "
        f"{_counted(len(errors), 'error', 'errors')}; it stays "
        f"{rfc.state}",
        tuple(finding.message for finding in errors)),)


def errors_after(records: Records, rfc: Rfc, state: str,
                 schema: RfcSchema, vocabulary: Vocabulary,
                 board: frozenset[str]) -> tuple:
    """The error findings this RFC would have in ``state``."""
    return errors_as(records, moved_to(rfc, state), schema, vocabulary,
                     board)


def errors_as(records: Records, changed: Rfc, schema: RfcSchema,
              vocabulary: Vocabulary, board: frozenset[str]) -> tuple:
    """The error findings an RFC would have, read as ``changed``.

    Every writer asks this before it writes: the checker's errors are
    the one rule set, whichever field the write changes.
    """
    others = tuple(changed if each.name == changed.name else each
                   for each in records.rfcs)
    findings = check(replace(records, rfcs=others), schema, vocabulary,
                     board)
    return errors_in(findings, changed)


def moved_to(rfc: Rfc, state: str) -> Rfc:
    """The RFC as its header would read after the line edit."""
    return replace(rfc, state=state,
                   header={**rfc.header, STATE_FIELD: state})


def perform(store: Path, move: Move, identity: Identity) -> str | None:
    """Write the state line, and commit the RFC's directory.

    Returns:
        The commit's hash, or None when there was nothing to commit.

    Raises:
        TaskError: the header does not hold exactly one ``state:`` line.
        RoadyError: git refused the commit; the edit stays on disk.
    """
    if move.changes_state:
        set_field(store / move.directory / META_FILE, STATE_FIELD,
                  move.state)
    return commit_rfc(store, move.directory,
                      titled_message(move.state, move.rfc_id, move.title),
                      identity)


def _flow_refusal(rfc: Rfc, state: str,
                  schema: RfcSchema) -> Refusal | None:
    flow = schema.flow
    if state not in flow:
        return Refusal(f"'{state}' is not an RFC state",
                       (f"the states are {', '.join(flow)}",))
    if rfc.state not in flow:
        return Refusal(f"{rfc.id} is in '{rfc.state}', which is not an "
                       f"RFC state",
                       ("roady rfc check names it; repair the header "
                        "by hand",))
    if state == rfc.state or state in flow[rfc.state]:
        return None
    targets = ", ".join(flow[rfc.state])
    return Refusal(
        f"{rfc.id} is {rfc.state}; the flow does not move it to {state}",
        (f"from {rfc.state} it moves to "
         f"{targets or 'nothing; it is final'}",))


def _counted(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"
