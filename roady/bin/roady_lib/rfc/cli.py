"""The ``rfc`` group's command line: parse, call, print.

``new``, ``state``, ``review`` and ``verdict`` are the writers: each
commits the RFC's directory alone and reports what it carried and left,
through the task group's ``report_committed``. ``check`` exits 2 on an
error, and the three others on a refusal, as ``task check`` and ``task
place`` do. ``path``, ``waiting``, ``show``, ``outcomes``, ``signed``
and ``perspective`` read; ``perspective`` reads the working directory's
repository rather than the store. Everything a command decides
is decided in the modules beside this one; what is here is the wording
and the exit code.

The module imports ``task.cli`` for its reporters. A store write is
reported the same way whichever group made it, so the wording has one
home.

``--roadmap`` is the entry point's, as for every group: it names the
store, and every command here but ``perspective`` reads or writes the
store alone.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import Sequence

from ..configuration import Configuration
from ..exits import EXIT_OK
from ..task.cli import (
    report_committed,
    report_nothing_committed,
    report_refusals,
)
from ..task.ids import BRANCH, REMOTE, WORKING_TREE, is_slug
from ..task.paths import repository_relative
from ..task.transition import titled_message
from . import flow, review, rows, verdict
from .checking import (
    HUMAN,
    OPTION,
    PENDING,
    RECORDED_BY,
    check,
    declares,
    errors_in,
)
from .errors import RfcError
from .layout import render
from .ids import directories_claiming, rfc_sweep
from .loading import board_ids, load_rfc_schema, load_rfcs, load_vocabulary
from .model import (
    ERROR,
    WARNING,
    Finding,
    Records,
    Rfc,
    Unreadable,
    Vocabulary,
)
from .new import NEW_STATE, Allocation, allocate, create
from .outcomes import outcomes
from .perspectives import perspective_file
from .schema import RfcSchema
from .signed import signed
from .waiting import waiting
from .writing import account, commit_rfc, state_command

# Findings are an answer, not a failure, as for ``task check``: 1 stays
# "could not do the work".
EXIT_FINDINGS = 2

# What ``rfc outcomes`` says of one reviewed RFC.
CHANGED = "changed"
UNCHANGED = "unchanged"

# What ``rfc signed`` marks a verdict a later one replaced with.
EARLIER = "earlier"

# One sentence, said in the same words wherever a verdict in a human's
# name is described: help, reference, toolbox, README.
KEPT = "Every verdict ever recorded stays: a re-answer keeps the earlier one."


def add_group(groups) -> None:
    """Register this group and its commands on the top-level parser."""
    parser = groups.add_parser(
        "rfc",
        help="questions for the maintainer: one record each, its state, "
             "and who it waits for",
        description="Create an RFC with a free id (new), move it along "
                    "the flow the store's schema declares (state), read "
                    "every RFC against that schema (check), list the "
                    "proposed RFCs a human has not answered (waiting), "
                    "show one in the layout a maintainer reads (show), "
                    "print where a perspective's file is (perspective), "
                    "write an agent's review into its pending row "
                    "(review), count how often a review changed the "
                    "outcome (outcomes), write a verdict in a human's "
                    "name (verdict), and list every verdict recorded in "
                    "a human's name (signed).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_new_command(commands)
    _add_path_command(commands)
    _add_check_command(commands)
    _add_waiting_command(commands)
    _add_show_command(commands)
    _add_state_command(commands)
    _add_perspective_command(commands)
    _add_review_command(commands)
    _add_outcomes_command(commands)
    _add_verdict_command(commands)
    _add_signed_command(commands)


def _run_new(arguments) -> int:
    configuration = arguments.configuration
    store = configuration.store
    slug = _validated_slug(arguments.slug)
    schema = load_rfc_schema(store)
    swept = rfc_sweep(store, schema.directory, schema.id_prefix)
    allocation = allocate(swept, schema, slug, arguments.title)
    if arguments.dry_run:
        report_allocation(configuration, allocation, dry_run=True)
        print("next: drop --dry-run to create it")
        return EXIT_OK
    create(store, allocation)
    report_allocation(configuration, allocation, dry_run=False)
    # Committed here, as task new commits: an RFC nobody committed is
    # one no other worktree sees.
    written = commit_rfc(
        store, allocation.directory,
        titled_message("create", allocation.rfc_id, arguments.title),
        configuration.identity)
    report_write(configuration, allocation.directory, written,
                 allocation.rfc_id, NEW_STATE)
    print(f"next: fill them; {state_command(allocation.rfc_id, NEW_STATE)}"
          f" commits the edits, and roady rfc check reads them")
    return EXIT_OK


def _validated_slug(text: str) -> str:
    if not is_slug(text):
        raise RfcError(
            f"'{text}' is not a slug; lower case words and digits "
            f"joined by single hyphens, as in keep-deleted-notes")
    return text


def report_allocation(configuration: Configuration,
                      allocation: Allocation, dry_run: bool) -> None:
    """The id, what it was chosen against, and the two files."""
    swept = allocation.sweep
    refs = swept.counted(BRANCH, REMOTE)
    trees = swept.counted(WORKING_TREE)
    print(f"{allocation.rfc_id}: next free; "
          f"{counted(refs, 'branch', 'branches')} and "
          f"{counted(trees, 'working tree', 'working trees')} claim "
          f"{counted(len(swept.claimed_ids), 'id', 'ids')}")
    verb = "would create " if dry_run else ""
    named = [f"{verb}{in_store(configuration, file.path)}"
             for file in allocation.files]
    width = max(len(name) for name in named)
    for name, file in zip(named, allocation.files):
        print(f"  {name.ljust(width)}  {file.summary}")


def report_write(configuration: Configuration, directory: str,
                 written: str | None, rfc_id: str, state: str) -> None:
    """The commit and its account, or the sentence saying there was
    none and what is left beside it."""
    found = account(configuration.store, directory, written, rfc_id,
                    state)
    if written is None:
        report_nothing_committed(configuration,
                                 f"{rfc_id} is already {state}", found)
        return
    report_committed(configuration, written, found)


def _run_path(arguments) -> int:
    configuration = arguments.configuration
    schema = load_rfc_schema(configuration.store)
    records = load_rfcs(configuration.store, schema)
    name = located(records, schema, arguments.id, configuration)
    print(in_store(configuration, f"{schema.directory}/{name}"))
    return EXIT_OK


def in_store(configuration: Configuration, path: str) -> str:
    """A path in the store, as this repository names it.

    Through ``repository_relative``, which normalises first: a store
    declared ``../roadmap`` would otherwise print as ``../roadmap/...``,
    a path that resolves only from the root.
    """
    return repository_relative(configuration.root,
                               configuration.store / path)


def located(records: Records, schema: RfcSchema, rfc_id: str,
            configuration: Configuration) -> str:
    """The one directory claiming this id, or the error saying why not.

    Raises:
        RfcError: no directory claims it, or more than one does.
    """
    names = directories_claiming(records.names, schema.id_prefix, rfc_id)
    where = in_store(configuration, schema.directory)
    if not names:
        raise RfcError(f"no RFC with id '{rfc_id}' in {where}")
    if len(names) > 1:
        raise RfcError(f"'{rfc_id}' is claimed by {len(names)} "
                       f"directories in {where}: {', '.join(names)}; "
                       f"roady rfc check reports it")
    return names[0]


def _run_state(arguments) -> int:
    """Move an RFC along the flow, or say why not; a refusal writes
    nothing."""
    configuration = arguments.configuration
    store = configuration.store
    schema = load_rfc_schema(store)
    records = load_rfcs(store, schema)
    rfc = readable(records, located(records, schema, arguments.id,
                                    configuration))
    refused = flow.refusals(records, rfc, arguments.state, schema,
                            load_vocabulary(store, schema),
                            board_ids(store))
    if refused:
        return report_refusals(refused)
    move = flow.plan(rfc, arguments.state)
    report_move(configuration, move)
    written = flow.perform(store, move, configuration.identity)
    report_write(configuration, move.directory, written, move.rfc_id,
                 move.state)
    return EXIT_OK


def readable(records: Records, name: str) -> Rfc:
    """The RFC read from that directory, or why it could not be.

    Raises:
        RfcError: its header could not be read.
    """
    found = records.named(name)
    if isinstance(found, Unreadable):
        raise RfcError(f"{found.path} {found.reason}; roady rfc check "
                       f"reports it")
    return found


def report_move(configuration: Configuration, move: flow.Move) -> None:
    """The move, and the git it is committed with, before the writing."""
    if move.changes_state:
        print(f"{move.rfc_id}: {move.previous} -> {move.state}")
    else:
        print(f"{move.rfc_id}: {move.state}")
    store = repository_relative(configuration.root, configuration.store)
    print(f"  git -C {store} commit -- {move.directory}")


def _run_waiting(arguments) -> int:
    """The proposed RFCs a human has not answered, one line each."""
    store = arguments.configuration.store
    schema = load_rfc_schema(store)
    records = load_rfcs(store, schema)
    report_unreadable(records)
    found = waiting(records.rfcs)
    if not found:
        print("no proposed RFC waits for a human reviewer")
        return EXIT_OK
    blocked = [f"blocks {counted(len(rfc.blocked), 'task', 'tasks')}"
               for rfc in found]
    id_width = max(len(rfc.id) for rfc in found)
    blocked_width = max(len(text) for text in blocked)
    for rfc, text in zip(found, blocked):
        print(f"{rfc.id.ljust(id_width)}  {text.ljust(blocked_width)}  "
              f"{rfc.title}")
    return EXIT_OK


def report_unreadable(records: Records) -> None:
    """A list computed over the readable headers says what it skipped."""
    if records.unreadable:
        count = counted(len(records.unreadable), "RFC header",
                        "RFC headers")
        print(f"warning: {count} could not be read and are not listed; "
              f"roady rfc check names them", file=sys.stderr)


def _run_show(arguments) -> int:
    """One RFC in the layout a maintainer reads."""
    configuration = arguments.configuration
    store = configuration.store
    schema = load_rfc_schema(store)
    records = load_rfcs(store, schema)
    rfc = readable(records, located(records, schema, arguments.id,
                                    configuration))
    findings = check(records, schema, load_vocabulary(store, schema),
                     board_ids(store))
    print(render(rfc, errors_in(findings, rfc)), end="")
    return EXIT_OK


def _run_perspective(arguments) -> int:
    """The absolute path of one perspective's file."""
    print(perspective_file(arguments.configuration.root, arguments.name))
    return EXIT_OK


def _run_review(arguments) -> int:
    """Fill one pending agent row, or say why not; a refusal writes
    nothing."""
    configuration = arguments.configuration
    store = configuration.store
    schema = load_rfc_schema(store)
    records = load_rfcs(store, schema)
    rfc = readable(records, located(records, schema, arguments.id,
                                    configuration))
    planned = review.plan(rfc, arguments.perspective, arguments.verdict,
                          arguments.comment, date.today(),
                          arguments.option or "")
    refused = rows.refusals(records, rfc, planned,
                            review.row_refusal(rfc, arguments.perspective),
                            schema, load_vocabulary(store, schema),
                            board_ids(store))
    if refused:
        return report_refusals(refused)
    return write_verdict(configuration, rfc, planned,
                         review.message(planned))


def _run_verdict(arguments) -> int:
    """Write a verdict in a human's name, or say why not; a refusal
    writes nothing."""
    configuration = arguments.configuration
    store = configuration.store
    schema = load_rfc_schema(store)
    records = load_rfcs(store, schema)
    rfc = readable(records, located(records, schema, arguments.id,
                                    configuration))
    planned = verdict.plan(rfc, arguments.perspective, arguments.verdict,
                           arguments.comment, arguments.recorded_by,
                           date.today(), arguments.option or "")
    refused = rows.refusals(records, rfc, planned,
                            verdict.row_refusal(rfc, planned), schema,
                            load_vocabulary(store, schema),
                            board_ids(store))
    if refused:
        return report_refusals(refused)
    return write_verdict(configuration, rfc, planned,
                         verdict.message(planned))


def write_verdict(configuration: Configuration, rfc: Rfc,
                  planned: rows.Verdict, message: str) -> int:
    """Say the row, write it, and report the commit."""
    before = rfc.reviewers[planned.row]
    previous = " ".join(filter(None, (before.verdict, before.option)))
    given = " ".join(filter(None, (planned.verdict, planned.option)))
    recorded = (f", recorded by \"{planned.recorded_by}\""
                if planned.recorded_by else "")
    print(f"{planned.rfc_id}: {planned.perspective} ({planned.kind}) "
          f"{previous} -> {given}{recorded}")
    if before.verdict != PENDING and planned.kind == HUMAN:
        print(f"  {previous} {before.date} is kept in the row's history")
    store = repository_relative(configuration.root, configuration.store)
    print(f"  git -C {store} commit -- {planned.directory}")
    written = rows.perform(configuration.store, planned, message,
                           configuration.identity)
    report_write(configuration, planned.directory, written,
                 planned.rfc_id, rfc.state)
    return EXIT_OK


def _run_signed(arguments) -> int:
    """Every verdict in a human's name, newest first."""
    store = arguments.configuration.store
    schema = load_rfc_schema(store)
    records = load_rfcs(store, schema)
    report_unreadable(records)
    report_untraced(schema)
    found = signed(records.rfcs)
    if not found:
        print("no verdict is recorded in a human's name")
        return EXIT_OK
    lines = [(entry.date or "(no date)", entry.rfc_id, entry.title,
              entry.perspective,
              " ".join(filter(None, (entry.verdict, entry.option))),
              EARLIER if entry.earlier else "",
              f"recorded by {entry.recorded_by or '(not said)'}")
             for entry in found]
    print_columns(lines)
    return EXIT_OK


def print_columns(lines: Sequence[tuple[str, ...]]) -> None:
    """Aligned columns; one empty on every line is left out, and the
    last runs to the end of its line."""
    widths = [max(len(line[column]) for line in lines)
              for column in range(len(lines[0]) - 1)]
    for line in lines:
        cells = [cell.ljust(width) for cell, width in zip(line, widths)
                 if width]
        print("  ".join([*cells, line[-1]]))


def _run_outcomes(arguments) -> int:
    """One line per reviewed RFC, then the two counts."""
    store = arguments.configuration.store
    schema = load_rfc_schema(store)
    records = load_rfcs(store, schema)
    for entry in records.unreadable:
        print(f"warning: {entry.path} {entry.reason}; not counted",
              file=sys.stderr)
    found = outcomes(records.rfcs)
    id_width = max((len(outcome.rfc_id) for outcome in found), default=0)
    for outcome in found:
        said = CHANGED if outcome.changed else UNCHANGED
        line = f"{outcome.rfc_id.ljust(id_width)}  {said.ljust(9)}"
        print(f"{line}  {'; '.join(outcome.reasons)}".rstrip())
    changed = sum(1 for outcome in found if outcome.changed)
    print(f"{len(found)} reviewed · {changed} changed")
    return EXIT_OK


def _run_check(arguments) -> int:
    configuration = arguments.configuration
    store = configuration.store
    schema = load_rfc_schema(store)
    records = load_rfcs(store, schema)
    vocabulary = load_vocabulary(store, schema)
    report_vocabulary(vocabulary, schema)
    report_untraced(schema)
    findings = check(records, schema, vocabulary, board_ids(store))
    return report_check(configuration, records, findings)


def report_untraced(schema: RfcSchema) -> None:
    """Say once, on stderr, which human-verdict rules are not checked.

    The rules about who recorded a human's verdict and which option a
    human accepted hold where the schema's reviewer declares their key;
    a store whose format predates them is not asked, and is told so.
    """
    missing = [key for key in (RECORDED_BY, OPTION)
               if not declares(schema, key)]
    if not missing:
        return
    unchecked = {RECORDED_BY: "who recorded a human's verdict",
                 OPTION: "the option a human's accept names"}
    print(f"note: schema.yml's rfc reviewer declares no "
          f"{' and no '.join(missing)}; "
          f"{' and '.join(unchecked[key] for key in missing)} "
          f"{'is' if len(missing) == 1 else 'are'} not checked",
          file=sys.stderr)


def report_vocabulary(vocabulary: Vocabulary, schema: RfcSchema) -> None:
    """Say once, on stderr, which words are not compared, and why.

    One line for the whole run rather than a warning per RFC: a missing
    file is one fact about the store.
    """
    missing = [key for key in schema.vocabularies
               if not vocabulary.compares(key)]
    if not missing:
        return
    named = " and ".join(missing)
    if not vocabulary.present:
        said = f"{vocabulary.source} is not there"
    else:
        said = f"{vocabulary.source} declares no {named}"
    print(f"note: {said}; {named} are not compared", file=sys.stderr)


def report_check(configuration: Configuration, records: Records,
                 findings: Sequence[Finding]) -> int:
    """One line per finding, then the count; the exit code it means."""
    width = max(len(ERROR), len(WARNING))
    for finding in findings:
        named = in_store(configuration, finding.path)
        print(f"{finding.severity.ljust(width)}  {named}: "
              f"{finding.message}")
    errors = sum(1 for finding in findings if finding.severity == ERROR)
    warnings = len(findings) - errors
    print(f"{counted(len(records.names), 'RFC', 'RFCs')} read: "
          f"{counted(errors, 'error', 'errors')}, "
          f"{counted(warnings, 'warning', 'warnings')}")
    return EXIT_FINDINGS if errors else EXIT_OK


def counted(count: int, singular: str, plural: str) -> str:
    """A count and its noun, so that "1 tasks" never reaches a user."""
    return f"{count} {singular if count == 1 else plural}"


def _add_new_command(commands) -> None:
    parser = commands.add_parser(
        "new",
        help="create an RFC with the next free id, and commit it",
        description="Allocate the next free RFC id against every working "
                    "tree and branch of the store's repository, write "
                    "the header and the body in the shape the schema "
                    "declares — every key empty but the id, the title "
                    "and state: draft — and commit the directory in "
                    "the store.",
    )
    parser.add_argument("--slug", required=True,
                        help="the rest of the directory name, as "
                             "keep-deleted-notes")
    parser.add_argument("--title", required=True,
                        help="the question, in the words of whom it "
                             "matters to")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the id and the files; write nothing")
    parser.set_defaults(run=_run_new)


def _add_path_command(commands) -> None:
    parser = commands.add_parser(
        "path",
        help="print where an RFC is",
        description="Print the directory of the RFC with this id, one "
                    "line and nothing else.",
    )
    parser.add_argument("id", help="the RFC id, as RFC001")
    parser.set_defaults(run=_run_path)


def _add_check_command(commands) -> None:
    parser = commands.add_parser(
        "check",
        help="read every RFC against the schema; exit 2 on an error",
        description="Read every RFC header against the rfc section of "
                    "the store's schema.yml. A closed set broken, a key "
                    "missing or unknown, an option or a task named that "
                    "is not there, or accepted without an answer and "
                    "every required accept is an error, and exits 2. A "
                    "word outside rfcs/vocabulary.yml and fewer than 2 "
                    "or more than 4 options are warnings.",
    )
    parser.set_defaults(run=_run_check)


def _add_waiting_command(commands) -> None:
    parser = commands.add_parser(
        "waiting",
        help="list the proposed RFCs a human reviewer has not answered",
        description="One line per proposed RFC with a human reviewer "
                    "whose verdict is pending, in id order: the id, "
                    "how many tasks it blocks, the title.",
    )
    parser.set_defaults(run=_run_waiting)


def _add_show_command(commands) -> None:
    parser = commands.add_parser(
        "show",
        help="print one RFC in the layout a maintainer reads",
        description="Print one RFC in a fixed order: title, why, the "
                    "state and the counts of blocked tasks and related "
                    "records, the reviewers, what needs attention when "
                    "anything does, and the options with the "
                    "recommendation marked.",
    )
    parser.add_argument("id", help="the RFC id, as RFC001")
    parser.set_defaults(run=_run_show)


def _add_state_command(commands) -> None:
    parser = commands.add_parser(
        "state",
        help="move an RFC to a state along the flow, and commit it",
        description="Write the state, along the moves the schema's "
                    "rfc flow lists, and commit the RFC's directory in "
                    "the store. A move the flow does not list, or one "
                    "after which the RFC would have an error finding, "
                    "is refused and exits 2. The state it already has "
                    "commits its edits.",
    )
    parser.add_argument("id", help="the RFC id, as RFC001")
    parser.add_argument("state", help="the state to move it to")
    parser.set_defaults(run=_run_state)


def _add_perspective_command(commands) -> None:
    parser = commands.add_parser(
        "perspective",
        help="print where a perspective's file is",
        description="Print the absolute path of the project's file for "
                    "this perspective, doc/perspectives/<name>.md from "
                    "the repository's root. No such file is an error "
                    "naming the files there are; so is a working "
                    "directory in no repository.",
    )
    parser.add_argument("name", help="the perspective, as engineering")
    parser.set_defaults(run=_run_perspective)


def _add_review_command(commands) -> None:
    parser = commands.add_parser(
        "review",
        help="write an agent's verdict into its pending row, and commit",
        description="Fill the one pending agent reviewer row of this "
                    "perspective with the verdict, the comment and "
                    "today's date, and commit the RFC's directory in "
                    "the store. A human's row, a row that already has "
                    "a verdict, a perspective with no pending agent "
                    "row, an RFC that is not draft or proposed, and a "
                    "write after which the RFC would have an error "
                    "finding are refused, exit 2, and nothing is "
                    "written.",
    )
    parser.add_argument("id", help="the RFC id, as RFC001")
    parser.add_argument("--perspective", required=True,
                        help="the pending agent row to fill, by its "
                             "perspective")
    parser.add_argument("--verdict", required=True,
                        help="questions, accept or reject")
    parser.add_argument("--comment", required=True,
                        help="the answer that decided the verdict, in a "
                             "sentence or two")
    parser.add_argument("--option",
                        help="with accept only, and optional: the option "
                             "the accept accepts, by its key")
    parser.set_defaults(run=_run_review)


def _add_outcomes_command(commands) -> None:
    parser = commands.add_parser(
        "outcomes",
        help="count how often an agent's review changed an RFC's outcome",
        description="One line per RFC with an agent's verdict: changed "
                    "when an agent rejected it or the answer is not the "
                    "recommended option, unchanged otherwise; then how "
                    "many were reviewed and how many changed. Reads the "
                    "headers as they are now; writes nothing.",
    )
    parser.set_defaults(run=_run_outcomes)


def _add_verdict_command(commands) -> None:
    parser = commands.add_parser(
        "verdict",
        help="write a verdict in a human's name into their row, and "
             "commit",
        description="Fill the one human reviewer row of this "
                    "perspective with the verdict, the option an accept "
                    "accepts, the comment, today's date and who "
                    "recorded it, and commit the RFC's directory in the "
                    "store under a subject saying the verdict was "
                    "recorded in a human's name and by whom. "
                    f"{KEPT} An agent's row, an accept naming no "
                    "option, an option on questions or reject, an "
                    "empty --recorded-by, an RFC that is not draft or "
                    "proposed, and a write after which the RFC would "
                    "have an error finding are refused, exit 2, and "
                    "nothing is written.",
    )
    parser.add_argument("id", help="the RFC id, as RFC001")
    parser.add_argument("--perspective", required=True,
                        help="the human's row, by its perspective")
    parser.add_argument("--verdict", required=True,
                        help="questions, accept or reject")
    parser.add_argument("--comment", required=True,
                        help="the human's words, as they said yes to them")
    parser.add_argument("--option",
                        help="required with accept, refused otherwise: "
                             "the option the human accepts, by its key")
    parser.add_argument("--recorded-by", required=True,
                        help="who writes the row: maintainer, or lead")
    parser.set_defaults(run=_run_verdict)


def _add_signed_command(commands) -> None:
    parser = commands.add_parser(
        "signed",
        help="list every verdict recorded in a human's name",
        description="One line per verdict in a human reviewer row, the "
                    "current one and every earlier one, across every "
                    "RFC, newest first: the date, the RFC id and title, "
                    "the perspective, the verdict with the option the "
                    "human's accept named, 'earlier' on a verdict a "
                    f"later one replaced, and who recorded it. {KEPT} "
                    "Writes nothing.",
    )
    parser.set_defaults(run=_run_signed)
