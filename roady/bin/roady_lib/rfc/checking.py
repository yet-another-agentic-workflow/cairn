"""Does every RFC hold to the format the store declares?

Three kinds of rule, as the design note splits them:

```text
strict   a closed set broken (state, kind, role, verdict), a key
         missing or unknown, a malformed date, a duplicate option key,
         a recommendation or an answer naming no option, a task id not
         on the board, an id against its directory, an id two
         directories claim                                   -> error
soft     a signal or a perspective outside the vocabulary;
         fewer options than the schema's floor, or more than its
         ceiling                                             -> warning
across   accepted needs an answer and every required
         reviewer's accept, and chooses the option each
         required human accepted; a human's verdict, current
         or earlier, says who recorded it                    -> error
```

The closed sets, the keys, the types and the bounds are read from the
schema, so a field added there needs no change here. What stays in code
is what a few values *mean* — the constants below — and what a few
types mean: a ``date``, a ``task_id``, an ``option_key``.

Nothing here reads prose, git history or the disk. It cannot tell a
state edited by hand from one ``rfc state`` wrote; it says what the
header says now.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Iterator

from .ids import claimed_by, is_rfc_id
from .model import (
    Answer,
    ERROR,
    WARNING,
    Finding,
    Records,
    Rfc,
    Vocabulary,
)
from .schema import BODY_FILE, META_FILE, Field, RfcSchema, Structure

# The values whose meaning is a rule. The sets they belong to are the
# schema's; these are the ones this module has to understand.
ACCEPTED = "accepted"
HUMAN = "human"
AGENT = "agent"
REQUIRED = "required"
ACCEPT = "accept"
PENDING = "pending"

# The reviewer structure; the keys naming who wrote a row, the option
# an accept accepts, and the verdicts the row held before.
REVIEWER_STRUCTURE = "reviewer"
RECORDED_BY = "recorded_by"
OPTION = "option"
HISTORY = "history"

# The declared types whose meaning is a rule.
DATE_TYPE = "date"
TASK_ID_TYPE = "task_id"
OPTION_KEY_TYPE = "option_key"

# A type naming a record by id — task_id, record_id — ends in this; a
# list of them names each record once.
_ID_SUFFIX = "_id"

# The header key naming the RFC, which its directory has to start with.
ID_FIELD = "id"

_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


@dataclass(frozen=True)
class _Context:
    """What one RFC is judged against."""

    schema: RfcSchema
    vocabulary: Vocabulary
    board: frozenset[str]
    path: str
    option_keys: frozenset[str]


def check(records: Records, schema: RfcSchema, vocabulary: Vocabulary,
          board: frozenset[str]) -> tuple[Finding, ...]:
    """Every rule the store's RFCs break, directory by directory.

    Args:
        records: what the loader read, unreadable headers included.
        schema: the ``rfc:`` section.
        vocabulary: the words; a key it does not compare is skipped.
        board: every task id on the board.

    Returns:
        One finding per broken rule. Empty means every RFC holds.
    """
    findings = [Finding(entry.path, ERROR, entry.reason)
                for entry in records.unreadable]
    findings.extend(_claimed_twice(records, schema))
    for rfc in records.rfcs:
        findings.extend(check_rfc(rfc, schema, vocabulary, board))
    return tuple(findings)


def check_rfc(rfc: Rfc, schema: RfcSchema, vocabulary: Vocabulary,
              board: frozenset[str]) -> tuple[Finding, ...]:
    """Every rule one RFC breaks on its own.

    The rules across RFCs — an id two directories claim — are
    :func:`check`'s, since they need the others.
    """
    context = _Context(schema, vocabulary, board,
                       f"{rfc.path}/{META_FILE}",
                       frozenset(key for key in rfc.option_keys if key))
    return (*_identity(rfc, context),
            *_body(rfc),
            *_structure(rfc.header, schema.header, "", context),
            *_duplicate_keys(rfc, context),
            *_untraced_humans(rfc, context),
            *_acceptance(rfc, context),
            *_accepted_options(rfc, context))


def errors_of(findings: tuple[Finding, ...]) -> tuple[Finding, ...]:
    return tuple(finding for finding in findings
                 if finding.severity == ERROR)


def errors_in(findings: tuple[Finding, ...],
              rfc: Rfc) -> tuple[Finding, ...]:
    """The error findings in this RFC's directory, any file of it.

    Another RFC's errors are not in it: one broken RFC refuses no move
    of another, and shows in no other RFC's layout.
    """
    return tuple(finding for finding in errors_of(findings)
                 if finding.path.startswith(f"{rfc.path}/"))


def accepted_without_human(rfc: Rfc) -> bool:
    """An answer nobody human gave, which the layout has to show."""
    return (rfc.state == ACCEPTED
            and all(reviewer.kind != HUMAN for reviewer in rfc.reviewers))


def _identity(rfc: Rfc, context: _Context) -> Iterator[Finding]:
    """The id is an RFC id, and the directory's name starts with it."""
    prefix = context.schema.id_prefix
    if not rfc.id:
        if ID_FIELD in rfc.header:
            yield _error(context, f"{ID_FIELD} is empty")
        return
    if not is_rfc_id(rfc.id, prefix):
        yield _error(context, f"id '{rfc.id}' is not an RFC id, "
                              f"{prefix} and a number")
    elif claimed_by(prefix)(rfc.name) != rfc.id:
        yield _error(context, f"id {rfc.id} does not match its "
                              f"directory {rfc.name}")


def _body(rfc: Rfc) -> Iterator[Finding]:
    """The schema requires the prose file beside the header."""
    if not rfc.has_body:
        yield Finding(f"{rfc.path}/{BODY_FILE}", ERROR,
                      f"{BODY_FILE} is missing; the schema requires it")


def _claimed_twice(records: Records,
                   schema: RfcSchema) -> Iterator[Finding]:
    """One finding per directory sharing its id with another."""
    claim = claimed_by(schema.id_prefix)
    by_id: dict[str, list[str]] = {}
    for name in records.names:
        claimed = claim(name)
        if claimed is not None:
            by_id.setdefault(claimed, []).append(name)
    for rfc_id, names in by_id.items():
        if len(names) < 2:
            continue
        for name in names:
            yield Finding(f"{schema.directory}/{name}/{META_FILE}", ERROR,
                          f"{rfc_id} is claimed by {len(names)} "
                          f"directories: {', '.join(names)}")


def _structure(mapping: dict, structure: Structure, where: str,
               context: _Context) -> Iterator[Finding]:
    """A mapping's keys against its declaration, then each value."""
    for field in structure.required:
        if field.name not in mapping:
            yield _error(context, f"{where}{field.name} is missing")
    declared = {field.name for field in structure.fields}
    for key in mapping:
        if key not in declared:
            yield _error(context, f"{where}{key} is not a key the "
                                  f"schema declares")
    for field in structure.fields:
        if field.name in mapping:
            yield from _field(field, mapping[field.name],
                              f"{where}{field.name}", context)


def _field(field: Field, value, where: str,
           context: _Context) -> Iterator[Finding]:
    """One field's value, or each of a list's values."""
    if not field.is_list:
        yield from _value(field, value, where, context)
        return
    if value is None:
        value = []
    if not isinstance(value, list):
        yield _error(context, f"{where} is not a list")
        return
    yield from _bounds(field, len(value), where, context)
    yield from _repeated_ids(field, value, where, context)
    for index, item in enumerate(value, start=1):
        yield from _value(field, item, f"{where}[{index}]", context)


def _repeated_ids(field: Field, values: list, where: str,
                  context: _Context) -> Iterator[Finding]:
    """An id named twice in one list is a slip, counted once."""
    if not field.element_type.endswith(_ID_SUFFIX):
        return
    texts = [str(value).strip() for value in values
             if isinstance(value, (str, int))]
    for text in sorted({text for text in texts if texts.count(text) > 1}):
        yield _warning(context, f"{where} names {text} "
                                f"{texts.count(text)} times")


def _bounds(field: Field, count: int, where: str,
            context: _Context) -> Iterator[Finding]:
    """Fewer than the floor, or more than the ceiling, is a warning."""
    below, above = field.warn_below, field.warn_above
    if (below is not None and count < below) or (
            above is not None and count > above):
        yield _warning(context, f"{where} holds {count}; the schema "
                                f"expects {_range(below, above)}")


def _range(below: int | None, above: int | None) -> str:
    if below is None:
        return f"at most {above}"
    if above is None:
        return f"at least {below}"
    return f"{below} to {above}"


def _value(field: Field, value, where: str,
           context: _Context) -> Iterator[Finding]:
    """One value against its declared type."""
    structure = context.schema.structure_of(field)
    if structure is not None:
        yield from _nested(structure, field, value, where, context)
        return
    if isinstance(value, (dict, list)):
        yield _error(context, f"{where} is not a single value")
        return
    text = "" if value is None else str(value).strip()
    yield from _closed_set(field, text, where, context)
    yield from _typed(field, value, text, where, context)
    yield from _vocabulary(field, text, where, context)


def _nested(structure: Structure, field: Field, value, where: str,
            context: _Context) -> Iterator[Finding]:
    if value is None and field.nullable:
        return
    if not isinstance(value, dict):
        yield _error(context, f"{where} is not a mapping")
        return
    yield from _structure(value, structure, f"{where}.", context)


def _closed_set(field: Field, text: str, where: str,
                context: _Context) -> Iterator[Finding]:
    if not field.allowed or text in field.allowed:
        return
    allowed = ", ".join(field.allowed)
    said = f"'{text}' is" if text else "is empty, and"
    yield _error(context, f"{where} {said} not one of {allowed}")


def _typed(field: Field, value, text: str, where: str,
           context: _Context) -> Iterator[Finding]:
    """The types whose meaning is a rule. An empty value breaks none."""
    kind = field.element_type
    if not text:
        return
    if kind == DATE_TYPE and not _is_date(value):
        yield _error(context, f"{where} '{text}' is not a date, "
                              f"YYYY-MM-DD")
    elif kind == TASK_ID_TYPE and text not in context.board:
        yield _error(context, f"{where} names {text}, which is not on "
                              f"the board")
    elif kind == OPTION_KEY_TYPE and text not in context.option_keys:
        yield _error(context, f"{where} names option '{text}', which "
                              f"this RFC does not have")


def _vocabulary(field: Field, text: str, where: str,
                context: _Context) -> Iterator[Finding]:
    key = field.vocabulary
    vocabulary = context.vocabulary
    if not key or not text or not vocabulary.compares(key):
        return
    if not vocabulary.knows(key, text):
        yield _warning(context, f"{where} '{text}' is not a word in "
                                f"{vocabulary.source} {key}")


def _duplicate_keys(rfc: Rfc, context: _Context) -> Iterator[Finding]:
    keys = [key for key in rfc.option_keys if key]
    for key in sorted({key for key in keys if keys.count(key) > 1}):
        yield _error(context, f"option key '{key}' is used "
                              f"{keys.count(key)} times")


def _untraced_humans(rfc: Rfc, context: _Context) -> Iterator[Finding]:
    """A verdict in a human's name says who wrote it down.

    Nothing proves a person wrote a row, so the row names who did; the
    protection is against a verdict claimed for the maintainer, not
    against a forged one. Only where the schema declares the key: a
    store whose format has no ``recorded_by`` could not satisfy it.
    """
    if not declares(context.schema, RECORDED_BY):
        return
    rows = rfc.header.get("reviewers")
    for index, row in enumerate(rows if isinstance(rows, list) else [],
                                start=1):
        if not isinstance(row, dict) or str(row.get("kind")) != HUMAN:
            continue
        where = f"reviewers[{index}]"
        yield from _untraced(row, where, context)
        history = row.get(HISTORY)
        for number, entry in enumerate(
                history if isinstance(history, list) else [], start=1):
            if isinstance(entry, dict):
                yield from _untraced(entry, f"{where}.{HISTORY}[{number}]",
                                     context)


def declares(schema: RfcSchema, key: str) -> bool:
    """Does the schema's reviewer declare this key?

    The rules about who recorded a verdict and which option it accepts
    hold only where it does: a store whose format has no such key could
    not satisfy them.
    """
    reviewer = schema.structures.get(REVIEWER_STRUCTURE)
    return reviewer is not None and reviewer.field(key) is not None


def _untraced(row: dict, where: str,
              context: _Context) -> Iterator[Finding]:
    verdict = _scalar(row.get("verdict"))
    if verdict and verdict != PENDING and not _scalar(row.get(RECORDED_BY)):
        yield _error(context, f"{where} is a human's {verdict} with no "
                              f"{RECORDED_BY}; say who wrote it")


def _accepted_options(rfc: Rfc, context: _Context) -> Iterator[Finding]:
    """accepted chooses the option every required human accepted.

    A human's accept names the option it accepts, so an answer choosing
    another one would put a choice in their name they never made.
    """
    if (rfc.state != ACCEPTED or rfc.answer is None
            or not rfc.answer.chosen
            or not declares(context.schema, OPTION)):
        return
    for reviewer in rfc.reviewers:
        if (reviewer.kind == HUMAN and reviewer.role == REQUIRED
                and reviewer.verdict == ACCEPT
                and reviewer.option != rfc.answer.chosen):
            accepted = (f"accepted {reviewer.option}" if reviewer.option
                        else "named no option")
            yield _error(context,
                         f"answer.chosen is {rfc.answer.chosen}, but the "
                         f"required reviewer {reviewer.perspective} "
                         f"(human) {accepted}")


def _scalar(value) -> str:
    if value is None or isinstance(value, (dict, list)):
        return ""
    return str(value).strip()


def _acceptance(rfc: Rfc, context: _Context) -> Iterator[Finding]:
    """accepted needs a whole answer and every required reviewer's accept.

    A whole answer is one with nothing empty in it: an answer whose keys
    are all there and hold nothing would otherwise pass, and the layout
    would mark no option chosen. That ``chosen`` names an option of this
    RFC is the ``option_key`` rule's, in any state.
    """
    if rfc.state != ACCEPTED:
        return
    if rfc.answer is None:
        yield _error(context, "accepted without an answer")
    else:
        for name, value in _answer_parts(rfc.answer):
            if not value:
                yield _error(context, f"accepted with an empty "
                                      f"answer.{name}")
    for reviewer in rfc.reviewers:
        if reviewer.role == REQUIRED and reviewer.verdict != ACCEPT:
            yield _error(context,
                         f"accepted while the required reviewer "
                         f"{reviewer.perspective} ({reviewer.kind}) says "
                         f"{reviewer.verdict or 'nothing'}")


def _answer_parts(answer: Answer) -> tuple[tuple[str, str], ...]:
    return (("chosen", answer.chosen), ("rationale", answer.rationale),
            ("date", answer.date))


def _is_date(value) -> bool:
    if isinstance(value, date):
        return True
    text = str(value).strip()
    if not _DATE.match(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _error(context: _Context, message: str) -> Finding:
    return Finding(context.path, ERROR, message)


def _warning(context: _Context, message: str) -> Finding:
    return Finding(context.path, WARNING, message)
