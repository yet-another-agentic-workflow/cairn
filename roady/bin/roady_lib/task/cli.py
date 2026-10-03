"""The ``task`` group: where one task sits, and the rules that say so.

``new`` allocates the next free id against every branch and every
working tree, and writes the two files a task starts as. ``path``
answers "where is F048?", so that no file has to write the answer down,
and warns on stderr when that task's plan predates work it depends on —
an executor resolves an id with this command and with no other, so it
is where the warning has to be.
``organize`` puts a task in the tier its status implies. ``place`` puts
one in a milestone and in that milestone's order, which are two files
and one decision. ``check`` is the guard over four rules — a task named
by its path, a task whose location and status disagree, an id two
directories claim, and a task and a milestone that contradict each other
— and the pre-commit hook runs it. ``ready``, ``start`` and ``review``
are the status moves a skill makes, each committed in the store; only
``start`` refuses, a task in the backlog or the archive by its status
or by its directory, and the backlog is what it sends to ``ready``.
``accept`` makes the one transition that touches several: a
reviewed task set done, archived, and both committed in the store,
naming the commit that did the work — landing the branch first, or,
where ``main`` already holds the work and ``--sha`` names it, writing
the store alone.

``--roadmap`` is the entry point's, not this group's: every command
takes it, and it arrives as ``configuration.store``. It names the store
a command reads and writes, and nothing else — ``check`` still scans the
working tree it was run in, and ``accept`` still lands that tree's
branch.

Two prefixes are in play and they are not interchangeable.
``tasks_prefix`` is the store as the **worked** repository spells it,
and it is what the scan for a task named by its path looks for.
``store_sweep`` works in the **store's** repository, because that is
where an id is claimed.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Sequence

from ..configuration import Configuration
from ..errors import RoadyError
from ..exits import EXIT_ERROR, EXIT_OK
from ..repository import (
    ABBREVIATED_HASH,
    present_files,
    repository_name,
    repository_root,
)
from ..roadmap.aging import read_aging
from ..roadmap.deriving import deriving_tasks
from ..roadmap.loading import load_roadmap
from ..roadmap.model import Roadmap, Task
from ..roadmap.schema import id_prefixes, load_schema
from ..roadmap.touching import mentions, touching
from . import accept, landing, merged, placement, transition
from .accept import (
    CLOSES_FOOTER,
    MAIN_BRANCH,
    Acceptance,
    branch_state,
)
from .errors import TaskError
from .hook import install_hook
from .ids import (
    BRANCH,
    KIND_NAMES,
    REMOTE,
    WORKING_TREE,
    Claim,
    Conflict,
    Sweep,
    conflicts,
    is_slug,
    sweep,
)
from .milestone_list import AFTER, BEFORE, FIRST, LAST, Position
from .new import Allocation, allocate, create
from .paths import (
    Reference,
    path_references,
    repository_relative,
    task_directory,
)
from .placement import UNPLACED, Disagreement, Placement, disagreements
from .refusal import Refusal
from .tiers import Misplacement, misplaced, organize
from .transition import IN_PROGRESS_STATUS, READY_STATUS, REVIEW_STATUS

# Findings are an answer, not a failure: 1 stays "could not do the work".
EXIT_FINDINGS = 2

# A refusal is the same kind of answer — "not acceptable yet" — and a
# script has to be able to tell it from "git is missing".
EXIT_REFUSED = EXIT_FINDINGS

# What the task directory is called inside the roadmap store.
TASKS_DIRECTORY = "tasks"

# The skill that explains the fields a new task arrives empty. Named,
# not pathed: it ships with roady rather than with the project, so a
# path here would be this installation's and wrong in every checkout
# that reads the line. Printed at all because filling them in is the
# next step, and the skill is the only place saying what each one means.
CREATE_SKILL = "task-create"

__all__ = [
    "EXIT_FINDINGS",
    "EXIT_REFUSED",
    "TASKS_DIRECTORY",
    "TaskError",
    "add_group",
    "report_allocation",
    "report_findings",
    "report_placement",
    "report_landing",
    "report_merged",
    "report_refusals",
    "report_transition",
    "working_tree",
]


def add_group(groups) -> None:
    """Register this group and its commands on the top-level parser."""
    parser = groups.add_parser(
        "task",
        help="where one task sits, and the rules that put it there",
        description="Create a task with a free id, resolve a task id to "
                    "its directory, keep every task in the tier its "
                    "status implies, place one in a milestone and in "
                    "its order, report where any of those rules is "
                    "broken, move a task through ready, in-progress "
                    "and review, and accept a reviewed task.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_new_command(commands)
    _add_path_command(commands)
    _add_touching_command(commands)
    _add_deriving_command(commands)
    _add_organize_command(commands)
    _add_place_command(commands)
    _add_check_command(commands)
    _add_ready_command(commands)
    _add_start_command(commands)
    _add_review_command(commands)
    _add_accept_command(commands)


def tasks_prefix(configuration: Configuration) -> str:
    """The task directory as a scanned file would have to spell it.

    Relative to the **worked** repository, because what is scanned with
    it are that repository's own files — and spelled the same from every
    worktree of it, because they are the same files. It is not the
    prefix a sweep wants; see :func:`store_sweep`.
    """
    store = configuration.store
    return configuration.spelled(store / TASKS_DIRECTORY)


def store_sweep(configuration: Configuration) -> Sweep:
    """Every task id claimed in the repository that holds the store.

    Ids are claimed by the branches and working trees of whichever
    repository the tasks are committed to, and that is the store's. A
    store beside the worked repository has a git of its own, and asking
    the worked repository's git about a path outside it is refused —
    which is what happened until this went through the store instead.

    Where the store sits inside the worked repository the two roots are
    the same directory, so this is the sweep it always was.

    Args:
        configuration: for its ``store``; the root is not consulted.

    Raises:
        RoadyError: git is not installed, or the store is in no working
            tree.
    """
    store = configuration.store.resolve()
    root = repository_root(store)
    return sweep(root, repository_relative(root, store / TASKS_DIRECTORY))


def _run_new(arguments) -> int:
    configuration = arguments.configuration
    store = configuration.store
    slug = _validated_slug(arguments.slug)
    schema = load_schema(store)
    prefix = _validated_type(arguments.type, schema)
    swept = store_sweep(configuration)
    today = date.today().isoformat()
    allocation = allocate(swept, schema, prefix, slug, arguments.title,
                          today)
    if arguments.dry_run:
        report_allocation(configuration, allocation, arguments.dry_run)
        return EXIT_OK
    create(store, allocation, configuration.root)
    report_allocation(configuration, allocation, arguments.dry_run)
    # Committed here rather than left for the maintainer: the store
    # is one repository every worktree reads, and a task nobody has
    # committed is a task no other agent can see.
    return _run_transition(configuration, allocation.task_id, "create")


def _validated_type(text: str, schema: dict) -> str:
    """The kind letter, checked against the kinds the schema declares."""
    declared = id_prefixes(schema)
    prefix = text.strip().upper()
    if prefix not in declared:
        raise TaskError(
            f"'{text}' is not a task type; schema.yml declares "
            f"{', '.join(declared)}"
        )
    return prefix


def _validated_slug(text: str) -> str:
    """The rest of the directory name, checked before anything is read."""
    if not is_slug(text):
        raise TaskError(
            f"'{text}' is not a slug; lower case words and digits "
            f"joined by single hyphens, as in allocate-ids"
        )
    return text


def _run_path(arguments) -> int:
    configuration = arguments.configuration
    print(task_directory(arguments.id, configuration.store,
                         configuration.root))
    _report_aging(configuration.store, arguments.id)
    return EXIT_OK


def _report_aging(roadmap_root: Path, task_id: str) -> None:
    """Say on stderr when this task's plan predates what it waits on.

    Stdout stays exactly one line, because every skill composes
    ``cat "$(roady task path <ID>)"/30-plan.md`` and a second line
    breaks all of them. The roadmap is read again here rather than
    reused: ``paths.py`` owns the lookup and answers with a string, and
    only the model can say what a task depends on.

    Silent when git cannot be asked at all. This command's job is to
    print a path, and a warning that a derived check was unavailable is
    not worth a line beside one.
    """
    roadmap = load_roadmap(roadmap_root)
    aging = read_aging(roadmap.root, roadmap, (task_id,))
    for finding in aging.findings:
        print(f"warning: {finding.line}", file=sys.stderr)


def _run_touching(arguments) -> int:
    """Which unfinished tasks are already in each of these paths.

    Every queried path in one answer, because the store is read once
    however many are asked about. This is the question cairn's
    ``context`` asks, and the reason it is a command: the two tools
    ship separately, and the answer is a statement about tasks.
    """
    roadmap = load_roadmap(arguments.configuration.store)
    scanned = mentions(roadmap)
    found = [(query, touching(scanned, query))
             for query in arguments.path]
    if arguments.json:
        print(json.dumps({"paths": [_touching_payload(query, touched)
                                    for query, touched in found]},
                         indent=2))
    else:
        for line in _touching_lines(found):
            print(line)
    return EXIT_OK


def _touching_payload(query: str, touched) -> dict:
    return {
        "path": query,
        "tasks": [{"id": touch.task.id, "status": touch.task.status,
                   "title": touch.task.title, "path": touch.task.path,
                   "matched": list(touch.matched)}
                  for touch in touched],
    }


def _touching_lines(found) -> list[str]:
    lines: list[str] = []
    for query, touched in found:
        if lines:
            lines.append("")
        lines.append(query)
        if not touched:
            lines.append("  no task names this path")
            continue
        lines.extend(f"  {touch.task.id}  {touch.task.status}  "
                     f"{touch.task.title}" for touch in touched)
    return lines


def _run_deriving(arguments) -> int:
    """Which tasks name this record in ``derives_from``.

    The reverse of an edge only ever written forward. cairn's ``adr
    graph`` prints it beside the edges it computes itself.
    """
    roadmap = load_roadmap(arguments.configuration.store)
    found = deriving_tasks(roadmap, arguments.id)
    if arguments.json:
        print(json.dumps({"tasks": [{"id": link.id,
                                     "status": link.status,
                                     "title": link.title}
                                    for link in found]}, indent=2))
    else:
        for link in found:
            print(f"{link.id}  {link.status}  {link.title}")
    return EXIT_OK


def working_tree(configuration: Configuration, command: str,
                 need: str = "reads a working tree") -> Path:
    """The checkout this command acts on, or why there is not one.

    ``accept`` lands a working tree's branch and ``check
    --install-hook`` configures its git. They are the two that cannot
    run from inside a store — which has no checkout above it and must
    not name one on a command's behalf: a project is worked by several
    worktrees at once, and the one a stored path named would be
    somebody else's. ``check`` itself runs there, and leaves out only
    the scan a working tree is needed for. The same holds where
    ``--roadmap`` names a store from no repository at all: the store's
    parent would be a guess, and is not offered to these.

    Raised rather than refused. A :class:`Refusal` is an answer about
    the task — "F074 is ready, not review" — and this is the wrong
    place to have asked, which is a different thing.

    Args:
        configuration: for its root, which is None inside a store.
        command: the name to put in the message.
        need: what the command does with the working tree, as the
            message says it.

    Raises:
        TaskError: the working directory is a store, or in no
            repository.
    """
    if configuration.root is not None:
        return configuration.root
    raise TaskError(
        f"'task {command}' {need}, and "
        f"{configuration.store} is a store rather than one. Run it "
        f"from the worktree holding the work; roady will not name a "
        f"checkout on your behalf, because a project is worked by "
        f"several at once."
    )


def _run_organize(arguments) -> int:
    configuration = arguments.configuration
    roadmap = load_roadmap(configuration.store)
    moved = organize(roadmap, arguments.id)
    if not moved:
        print("nothing to move")
        return EXIT_OK
    for finding in moved:
        print(f"{_named(configuration, finding.source)} -> "
              f"{_named(configuration, finding.destination)}")
    return EXIT_OK


def _run_check(arguments) -> int:
    """The four rules over the board, or over the tasks named.

    The store read goes to stderr first, because a clean board reads as
    success whichever board it was — and a worktree that found the
    wrong one used to say ``no findings`` like any other.
    """
    configuration = arguments.configuration
    print(f"store: {configuration.store.resolve()}", file=sys.stderr)
    if arguments.install_hook:
        return _install_hook(configuration, arguments.id)
    roadmap = load_roadmap(configuration.store)
    named = {_task(roadmap, task_id).id for task_id in arguments.id}
    found = (_path_references(configuration), misplaced(roadmap),
             conflicts(store_sweep(configuration).claims),
             disagreements(roadmap))
    return report_findings(configuration,
                           *(_about(findings, named)
                             for findings in found))


def _install_hook(configuration: Configuration,
                  task_ids: Sequence[str]) -> int:
    """Turn the hook on for the working tree this was run in."""
    root = working_tree(configuration, "check --install-hook",
                        "configures a working tree's git")
    if task_ids:
        raise TaskError(
            f"'task check --install-hook' turns the hook on for every "
            f"commit and takes no task id; {', '.join(task_ids)} was "
            f"named"
        )
    print(install_hook(root))
    return EXIT_OK


def _path_references(configuration: Configuration) -> tuple:
    """Every task the working tree names by its path.

    A store is not a working tree, so there is nothing of the work's to
    scan, and scanning the store's own files would be a rule nobody has
    checked those files against. Said on stderr, so that a clean answer
    from a store is not read as a scan that found nothing.
    """
    root = configuration.root
    if root is None:
        print(f"path references not scanned: {configuration.store} is "
              f"a store, not a working tree", file=sys.stderr)
        return ()
    return path_references(root, present_files(root),
                           tasks_prefix(configuration))


def _about(findings: Sequence, task_ids: set[str]) -> tuple:
    """The findings about these tasks, or every one when none is named."""
    return tuple(finding for finding in findings
                 if not task_ids or finding.task_id in task_ids)


def _run_ready(arguments) -> int:
    return _run_transition(arguments.configuration, arguments.id,
                           "ready", READY_STATUS)


def _run_start(arguments) -> int:
    """Move a task into in-progress, unless its status forbids it.

    Refused before the transition reads anything else, so a refusal
    writes nothing in the store.
    """
    configuration = arguments.configuration
    roadmap = load_roadmap(configuration.store)
    refused = transition.start_refusals(_task(roadmap, arguments.id))
    if refused:
        return report_refusals(refused)
    return _run_transition(configuration, arguments.id, "start",
                           IN_PROGRESS_STATUS)


def _run_review(arguments) -> int:
    return _run_transition(arguments.configuration, arguments.id,
                           "review", REVIEW_STATUS)


def _run_transition(configuration: Configuration, task_id: str,
                    verb: str, status: str | None = None) -> int:
    """Move one task to [status] and commit it, or say why it did not.

    Shared by every command that ends a skill. ``status`` is None for
    `create`, which has just written a task and is committing it where
    it stands rather than moving it anywhere.
    """
    roadmap = load_roadmap(configuration.store)
    change = transition.plan(roadmap, _task(roadmap, task_id), status)
    report_status_change(configuration, change)
    written = transition.perform(roadmap, change,
                                 configuration.identity,
                                 transition.message(verb, change))
    report_commit(configuration, change, written)
    return EXIT_OK


def report_status_change(configuration: Configuration,
                         change: transition.Transition) -> None:
    """What this transition does, and the git it does it with.

    Printed before the writing, as ``report_transition`` is: the block
    stands whether the commit lands or not. The git command is printed
    because these write a repository the maintainer is not standing in,
    and a tool that edits somebody else's checkout silently is one
    nobody can check.

    Args:
        configuration: the repository the paths print relative to.
        change: what :func:`transition.plan` decided.
    """
    if change.changes_status:
        print(f"{change.task_id}: {change.previous_status} -> "
              f"{change.status}")
    else:
        print(f"{change.task_id}: {change.status}")
    if change.moves:
        print(f"  {_named(configuration, change.source)} -> "
              f"{_named(configuration, change.destination)}")
    # The paths print as the store spells them, not as this repository
    # does: they are the pathspec of a command run *in* the store, so a
    # line naming them from here would be a line that cannot be pasted.
    print(f"  git -C {configuration.relative(configuration.store)} "
          f"commit -- {' '.join(change.paths)}")


def report_commit(configuration: Configuration,
                  change: transition.Transition,
                  written: str | None) -> None:
    """The commit that was written, or why there was none.

    Nothing to commit is an answer rather than a failure, so it goes to
    stdout with an exit code of zero: re-running a transition after the
    maintainer asked for edits is ordinary.
    """
    if written is None:
        print(f"nothing to commit; {change.task_id} is already "
              f"{change.status} and its files are unchanged")
        return
    print(f"{configuration.relative(configuration.store)}: "
          f"committed {written[:ABBREVIATED_HASH]}")


def _run_accept(arguments) -> int:
    configuration = arguments.configuration
    root = working_tree(configuration, "accept")
    roadmap = load_roadmap(configuration.store)
    task = _task(roadmap, arguments.id)
    state = branch_state(root)
    if not state.commits and arguments.sha:
        return _run_accept_merged(configuration, roadmap, task, root,
                                  arguments)
    place = landing.read(root, configuration.store, state.branch)
    refused = accept.refusals(task, state) + landing.refusals(place)
    if refused:
        return report_refusals(refused)
    acceptance = accept.plan(task, state)
    work = tuple(arguments.sha or ()) or _recorded_work(configuration,
                                                        acceptance)
    report_transition(configuration, acceptance, arguments.dry_run, work)
    if arguments.dry_run:
        report_rehearsal(accept.rehearse(roadmap, acceptance, place,
                                         configuration.identity, work))
        return EXIT_OK
    landed = accept.land(roadmap, acceptance, place,
                         configuration.identity, work, _announce)
    return report_landing(configuration, place, landed)


def _run_accept_merged(configuration: Configuration, roadmap: Roadmap,
                       task: Task, root: Path, arguments) -> int:
    """Record work ``main`` already holds: the store, and nothing else.

    Taken where ``HEAD`` has nothing ahead of ``main`` and ``--sha``
    names the work. Nothing about landing is read, because nothing is
    landed: the worktree, its branch and ``main`` stay as they are.
    """
    work = merged.read(root, arguments.sha)
    refused = merged.refusals(task, work)
    if refused:
        return report_refusals(refused)
    acceptance = merged.plan(roadmap, task, work)
    report_merged(configuration, acceptance)
    if arguments.dry_run:
        return EXIT_OK
    written = merged.perform(roadmap, acceptance, configuration.identity)
    report_commit(configuration, acceptance.change, written)
    return EXIT_OK


def report_merged(configuration: Configuration,
                  acceptance: merged.MergedAcceptance) -> None:
    """What recording merged work does, before it is done.

    The transition and the store's git, as every status move prints
    them; then the work recorded, and the line saying the worked
    repository is not touched — the difference from a landing accept,
    and the one a reader would otherwise have to infer from an absence.
    The footer warning goes to stderr, as a landing accept's does.

    Args:
        configuration: the repository the paths print relative to.
        acceptance: what :func:`merged.plan` decided.
    """
    report_status_change(configuration, acceptance.change)
    print(f"  recording {', '.join(acceptance.work)}")
    print(f"  {MAIN_BRANCH} already holds the work: nothing merged, no "
          f"branch switched or deleted")
    if not acceptance.closed_by_a_commit:
        print(f"no commit --sha names carries '{CLOSES_FOOTER} "
              f"{acceptance.change.task_id}'.\nThe footer is a "
              f"cross-check; check --sha names this task's work.",
              file=sys.stderr)


def _recorded_work(configuration: Configuration,
                   acceptance: Acceptance) -> tuple[str, ...]:
    """The commits the store records, when the maintainer named none.

    The branch tip of the repository this was run in — which ``accept``
    has already read, checked for the footer and printed. Asking for it
    again as ``--sha`` made the maintainer copy a hash out of the line
    directly above the prompt.

    The repository is named by its git directory rather than by the
    working tree, so several worktrees of one repository record one
    name (:func:`repository_name`).

    ``--sha`` replaces this entirely rather than adding to it: a change
    spanning two repositories names both, and a caller that says which
    commits did the work is not half-guessing.

    Args:
        configuration: for the root this command was run in.
        acceptance: the transition, for the tip it already read.

    Returns:
        One ``<repo>@<sha>`` entry, for this repository.
    """
    return (f"{repository_name(configuration.root)}@"
            f"{acceptance.tip.short}",)


def _announce(command: str) -> None:
    """One line per git command, printed before it runs.

    Before rather than after, so a command that hangs or refuses is one
    the reader has already seen named.
    """
    print(f"  {command}")


def _run_place(arguments) -> int:
    configuration = arguments.configuration
    roadmap = load_roadmap(configuration.store)
    task = _task(roadmap, arguments.id)
    position = _position(arguments)
    refused = placement.refusals(roadmap, task, arguments.milestone,
                                 position)
    if refused:
        return report_refusals(refused)
    placed = placement.plan(roadmap, task, arguments.milestone, position)
    report_placement(configuration, placed)
    placement.perform(placed)
    return EXIT_OK


def _task(roadmap: Roadmap, task_id: str) -> Task:
    """The task that id names, or the error saying it names none.

    The two commands that act on one task ask the same question, and a
    second spelling of the answer is a second thing to keep true.
    """
    task = roadmap.task(task_id)
    if task is None:
        raise TaskError(f"no task with id '{task_id}' in the roadmap")
    return task


def _position(arguments) -> Position | None:
    """The position the four flags asked for, or None for no flag.

    Each anchor is upper-cased rather than resolved through the
    roadmap: what has to carry the id is the milestone's list, and a
    list may name an id no task has — which is a finding of its own,
    not a reason to refuse the fix.
    """
    if arguments.after:
        return Position(AFTER, arguments.after.strip().upper())
    if arguments.before:
        return Position(BEFORE, arguments.before.strip().upper())
    if arguments.first:
        return Position(FIRST)
    if arguments.last:
        return Position(LAST)
    return None


def report_transition(configuration: Configuration,
                      acceptance: Acceptance, dry_run: bool,
                      work: Sequence[str] = ()) -> None:
    """Print what accepting this task does, before it is done.

    Printed first so that it stands whether the write succeeds or not,
    and identical either way but for the verb — a dry run has to be
    readable as the thing it is a rehearsal of.

    Args:
        configuration: where the roadmap is, so both paths print from
            the repository root.
        acceptance: the transition.
        dry_run: True when nothing will be written.
        work: the commits the transition records, as ``<repo>@<sha>``.
    """
    plural = "" if acceptance.commit_count == 1 else "s"
    verb = "would commit" if dry_run else "committing"
    print(f"{acceptance.task_id}: {acceptance.previous_status} -> "
          f"{acceptance.status}")
    print(f"  {acceptance.commit_count} commit{plural} ahead of "
          f"{MAIN_BRANCH}; the tip is {acceptance.tip.short} "
          f"\"{acceptance.tip.subject}\"")
    print(f"  {_named(configuration, acceptance.source)} -> "
          f"{_named(configuration, acceptance.destination)}")
    print(f"  {verb} that in "
          f"{configuration.relative(configuration.store)}, as "
          f"{configuration.identity.name}")
    if work:
        print(f"  recording {', '.join(work)}")
    _warn_when_no_commit_closes_it(acceptance)


def report_rehearsal(commands: Sequence[str]) -> None:
    """The commands a real run would issue, and none of them run."""
    for command in commands:
        print(f"  {command}")


def report_landing(configuration: Configuration,
                   place: landing.Landing,
                   landed: accept.Landed) -> int:
    """What was written, or what failed and what is left to do.

    A partial landing is a real state — two repositories with no
    transaction between them — so it is reported as the commands that
    finish it rather than as a traceback. What went wrong goes to
    stderr; stdout stays the record of what was done.

    Args:
        configuration: where the store is, so the commit is named with
            the repository it was written in.
        place: where the branches went, for the branch to name at the
            end.
        landed: what ran, what was committed, and what is left.

    Returns:
        The exit code: zero when everything landed, and "could not do
        its work" when something is left.
    """
    if landed.committed is not None:
        print(f"{configuration.relative(configuration.store)}: "
              f"committed {landed.committed[:ABBREVIATED_HASH]}")
    if landed.finished:
        print(f"{place.home_branch} is now level with {MAIN_BRANCH}")
        return EXIT_OK
    print(landed.failure, file=sys.stderr)
    print("what is left to do:", file=sys.stderr)
    for command in landed.remaining:
        print(f"  {command}", file=sys.stderr)
    return EXIT_ERROR


def report_placement(configuration: Configuration,
                     placed: Placement) -> None:
    """Print where the task ends up, and which file says so.

    Printed before the writing, as ``accept`` does: the block stands
    whether every write lands or not, and a partial write is a finding
    ``check`` reports rather than a state this has to describe.

    Args:
        configuration: the repository the written files print relative
            to.
        placed: what :func:`placement.plan` decided.
    """
    print(_placement_line(placed))
    named = [configuration.relative(write.path)
             for write in placed.writes]
    width = max(len(name) for name in named)
    for name, write in zip(named, placed.writes):
        print(f"  {name.ljust(width)}  {write.summary}")
    for note in placed.notes:
        print(f"  {note}")


def _placement_line(placed: Placement) -> str:
    """The task, where it was, where it goes, and where in the order."""
    previous = placed.previous_milestone or UNPLACED
    milestone = placed.milestone or UNPLACED
    where = ("" if placed.position is None
             else f", {placed.position.description}")
    if previous == milestone:
        return f"{placed.task_id}: {milestone}{where}"
    return f"{placed.task_id}: {previous} -> {milestone}{where}"


def report_refusals(refused: Sequence[Refusal]) -> int:
    """Print why the task cannot be accepted, and return what that means.

    Everything goes to stderr and stdout stays empty: this command's
    stdout is the record of a transition, and a refusal is not one.

    Args:
        refused: every reason that applies, in the order they were
            checked.

    Returns:
        ``EXIT_REFUSED``.
    """
    for refusal in refused:
        print(refusal.reason, file=sys.stderr)
        for detail in refusal.details:
            print(f"  {detail}", file=sys.stderr)
    return EXIT_REFUSED


def _warn_when_no_commit_closes_it(acceptance: Acceptance) -> None:
    """The footer is a cross-check, so a missing one warns and proceeds.

    A branch with no commit naming the task is usually the wrong branch,
    which is worth saying — and never worth refusing over, because a
    check that blocks is a source.
    """
    if acceptance.closed_by_a_commit:
        return
    print(f"no commit ahead of {MAIN_BRANCH} carries "
          f"'{CLOSES_FOOTER} {acceptance.task_id}'.\n"
          f"The footer is a cross-check; check you are on the right "
          f"branch.", file=sys.stderr)


def report_allocation(configuration: Configuration,
                      allocation: Allocation, dry_run: bool) -> None:
    """Print the id, what it was chosen against, and the two files.

    The sources are counted out loud because the number is how a reader
    tells a full sweep from one that saw a single checkout — which is
    the failure this command exists to prevent, and the one it could
    silently repeat.

    Args:
        configuration: where the roadmap is, so the new files print
            from the repository root.
        allocation: what was decided, and what the sweep read.
        dry_run: True when nothing was written.
    """
    swept = allocation.sweep
    refs = swept.counted(BRANCH, REMOTE)
    trees = swept.counted(WORKING_TREE)
    print(f"{allocation.task_id}: next free {allocation.prefix}; "
          f"{_counted(refs, 'branch', 'branches')} and "
          f"{_counted(trees, 'working tree', 'working trees')} claim "
          f"{_counted(len(swept.claimed_ids), 'id', 'ids')}")
    _report_new_files(configuration, allocation, dry_run)
    if dry_run:
        print("next: drop --dry-run to create it")
    else:
        print(f"next: fill them; the {CREATE_SKILL} skill says what "
              f"each means: roady skills path {CREATE_SKILL}")


def _report_new_files(configuration: Configuration,
                      allocation: Allocation, dry_run: bool) -> None:
    """The two files, and what each one leaves to be filled in."""
    verb = "would create " if dry_run else ""
    named = [f"{verb}{_named(configuration, file.path)}"
             for file in allocation.files]
    width = max(len(name) for name in named)
    for name, file in zip(named, allocation.files):
        print(f"  {name.ljust(width)}  {file.summary}")


def _counted(count: int, singular: str, plural: str) -> str:
    """A count and its noun, so that "1 branches" never reaches a user."""
    return f"{count} {singular if count == 1 else plural}"


def report_findings(configuration: Configuration,
                    references: Sequence[Reference],
                    misplacements: Sequence[Misplacement] = (),
                    conflicts: Sequence[Conflict] = (),
                    disagreeing: Sequence[Disagreement] = ()) -> int:
    """Print what the guard found, and return what that means.

    Args:
        configuration: where the roadmap is, so that both kinds of
            finding print a path from the repository root.
        references: tasks named by their path, in file order.
        misplacements: tasks whose location and status disagree, by id.
        conflicts: ids claimed by more than one directory, by id. This
            one leads with the id rather than a path, because there is
            no single path to name — and because the rule this
            repository runs on is that a task is named by its id.
        disagreeing: tasks and milestones that contradict each other,
            by id. It leads with the id for the same reason: the two
            files are the finding, so neither one of them is it.

    Returns:
        ``EXIT_OK`` when there is nothing to report, otherwise
        ``EXIT_FINDINGS`` — a finding is an answer, not a failure.
    """
    if not any((references, misplacements, conflicts, disagreeing)):
        print("no findings")
        return EXIT_OK
    for reference in references:
        print(f"{reference.file}:{reference.line}: "
              f"{reference.task_id} named by path")
    for finding in misplacements:
        print(f"{_named(configuration, finding.source)}: "
              f"{finding.status}, belongs in "
              f"{_tier_named(configuration, finding.destination)}")
    for conflict in conflicts:
        print(f"{conflict.task_id}: claimed as "
              f"{_claimants(conflict)}")
    for finding in disagreeing:
        print(f"{finding.task_id}: {finding.reason}")
    _say_what_to_do_instead(len(references), len(misplacements),
                            len(conflicts), len(disagreeing))
    return EXIT_FINDINGS


def _claimants(conflict: Conflict) -> str:
    """Every directory claiming one id, and where each of them is."""
    return " and ".join(_claimant(claim) for claim in conflict.claims)


def _claimant(claim: Claim) -> str:
    """One directory, and the source holding it.

    The kind is spelled out because a worktree's directory name and a
    branch name are routinely the same word here.
    """
    return f"{claim.name} ({claim.source}, {KIND_NAMES[claim.kind]})"


def _named(configuration: Configuration, path: str) -> str:
    """A roadmap-relative path as the repository names it."""
    return configuration.relative(configuration.store / path)


def _tier_named(configuration: Configuration, destination: str) -> str:
    """The tier directory a destination sits in, with a trailing slash."""
    tier = PurePosixPath(destination).parent.as_posix()
    return f"{_named(configuration, tier)}/"


def _say_what_to_do_instead(references: int, misplacements: int,
                            conflicts: int = 0,
                            disagreeing: int = 0) -> None:
    """Findings are the answer, so stdout stays one finding per line.

    Flushed first because the two streams are block-buffered when they
    are redirected into one file, and advice above the findings it is
    about reads as a different message.
    """
    sys.stdout.flush()
    if references:
        plural = "" if references == 1 else "s"
        print(f"{references} path reference{plural}. Name the task by "
              f"its id; 'bin/roady task path <ID>' resolves one. "
              f"See doc/roadmap/00-RULES.md.", file=sys.stderr)
    if misplacements:
        plural = "" if misplacements == 1 else "s"
        print(f"{misplacements} task{plural} out of place. "
              f"'bin/roady task organize' moves them, in the commit "
              f"that changed the status.", file=sys.stderr)
    if conflicts:
        plural = "" if conflicts == 1 else "s"
        print(f"{conflicts} duplicate id{plural}. An id is permanent "
              f"identity: rename one directory, and 'bin/roady task "
              f"new' allocates a free id against every branch. "
              f"See doc/roadmap/00-RULES.md.", file=sys.stderr)
    if disagreeing:
        plural = "" if disagreeing == 1 else "s"
        print(f"{disagreeing} milestone disagreement{plural}. The "
              f"milestone and its order are one decision: 'bin/roady "
              f"task place <ID> --milestone <v> --after <ID>' writes "
              f"both, and '--milestone none' takes a task out of the "
              f"plan.", file=sys.stderr)


def _add_new_command(commands) -> None:
    parser = commands.add_parser(
        "new",
        help="create a task, with the next id free everywhere",
        description="Allocate the next free id of a type against every "
                    "branch and every working tree — not against this "
                    "checkout — and write the two files a task starts "
                    "as. Every field needing judgement is left empty.",
    )
    parser.add_argument(
        "--type", required=True,
        help="the kind of task, as schema.yml declares it: F feature, "
             "T todo, B bug, D documentation, U unclear",
    )
    parser.add_argument(
        "--slug", required=True,
        help="the rest of the directory name: lower case words and "
             "digits joined by single hyphens",
    )
    parser.add_argument(
        "--title", required=True,
        help="what the task does, in the imperative",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="print the id and the files it would create, and write "
             "nothing",
    )
    parser.set_defaults(run=_run_new)


def _add_path_command(commands) -> None:
    parser = commands.add_parser(
        "path", help="print a task's directory, given its id",
    )
    parser.add_argument(
        "id", help="the task id, in any case: F048 and f048 both work",
    )
    parser.set_defaults(run=_run_path, guesses_repository=True)


def _add_touching_command(commands) -> None:
    parser = commands.add_parser(
        "touching",
        help="the unfinished tasks whose text names each of these "
             "paths",
        description="Read what every unfinished task says — its "
                    "description and its plan — and report the ones "
                    "naming a path this query could reach. The query "
                    "does not have to exist. Nothing here writes.",
    )
    parser.add_argument(
        "path", nargs="+",
        help="repo-relative files or directories, one section each",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the answer as JSON, with what matched",
    )
    parser.set_defaults(run=_run_touching, guesses_repository=True)


def _add_deriving_command(commands) -> None:
    parser = commands.add_parser(
        "deriving",
        help="the tasks whose derives_from names this record",
        description="Report every task carrying this record id in "
                    "derives_from, in id order. Nothing here writes.",
    )
    parser.add_argument(
        "id", help="the record id, in any case: P001 and p001 both work",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the answer as JSON",
    )
    parser.set_defaults(run=_run_deriving, guesses_repository=True)


def _add_organize_command(commands) -> None:
    parser = commands.add_parser(
        "organize",
        help="move each task into the tier its status implies",
    )
    parser.add_argument(
        "id", nargs="*",
        help="the tasks to move, in any case; every task when none is "
             "named",
    )
    parser.set_defaults(run=_run_organize)


def _add_check_command(commands) -> None:
    parser = commands.add_parser(
        "check",
        help="report every task named by its path, every task in the "
             "wrong tier, every id claimed twice, and every task and "
             "milestone that disagree",
    )
    parser.add_argument(
        "id", nargs="*",
        help="report only the findings about these tasks, in any case; "
             "every finding when none is named",
    )
    parser.add_argument(
        "--install-hook", action="store_true",
        help="run this check before every commit in this clone, "
             "through the tracked .githooks/pre-commit",
    )
    parser.set_defaults(run=_run_check)


def _add_place_command(commands) -> None:
    parser = commands.add_parser(
        "place",
        help="put a task in a milestone and in its order, in one step",
        description="Write the task's milestone and its position in "
                    "that milestone's order together. A milestone "
                    "without a position is refused: the order outranks "
                    "every score, and it is the half that gets "
                    "skipped.",
    )
    parser.add_argument(
        "id", help="the task id, in any case: F014 and f014 both work",
    )
    parser.add_argument(
        "--milestone",
        help=f"the milestone to place it in, as its meta.yml spells "
             f"it; '{UNPLACED}' takes the task out of the plan. "
             f"Without this, the task keeps the milestone it names and "
             f"only moves inside it",
    )
    position = parser.add_mutually_exclusive_group()
    position.add_argument(
        "--after", metavar="ID",
        help="put it directly below that task in the order",
    )
    position.add_argument(
        "--before", metavar="ID",
        help="put it directly above that task in the order",
    )
    position.add_argument(
        "--first", action="store_true",
        help="put it at the head of the order",
    )
    position.add_argument(
        "--last", action="store_true",
        help="put it at the end of the order",
    )
    parser.set_defaults(run=_run_place)


def _add_ready_command(commands) -> None:
    parser = commands.add_parser(
        "ready",
        help="set a prepared task ready and commit it in the store",
        description="What task-prepare ends in. The plan and the "
                    "description were written for the maintainer to "
                    "read uncommitted; this is the step that says they "
                    "have been read.",
    )
    parser.add_argument(
        "id", help="the task id, in any case: F060 and f060 both work",
    )
    parser.set_defaults(run=_run_ready)


def _add_start_command(commands) -> None:
    parser = commands.add_parser(
        "start",
        help="set a task in-progress and commit it in the store",
        description="What task-execute begins with, and what a task "
                    "sent back from review returns by. It moves a task "
                    "that is ready, review, blocked or already "
                    "in-progress, and refuses a backlog task — by its "
                    "status or by a directory still in backlog/ — "
                    "because its plan has not been read, and 'task "
                    "ready' records that it has. A task in archive/ is "
                    "refused whatever its status says.",
    )
    parser.add_argument(
        "id", help="the task id, in any case: F060 and f060 both work",
    )
    parser.set_defaults(run=_run_start)


def _add_review_command(commands) -> None:
    parser = commands.add_parser(
        "review",
        help="set a worked task ready for review and commit it in the "
             "store",
        description="What task-execute ends in. The log and the result "
                    "the execution wrote are committed with the "
                    "status, so the branch and the board say the same "
                    "thing.",
    )
    parser.add_argument(
        "id", help="the task id, in any case: F060 and f060 both work",
    )
    parser.set_defaults(run=_run_review)


def _add_accept_command(commands) -> None:
    parser = commands.add_parser(
        "accept",
        help="set a reviewed task done, archive it, and commit both "
             "in the store",
        description="Perform the whole review -> done transition, on "
                    "a branch that has not reached main: merge it, "
                    "record it in the store, put the worktree back and "
                    "drop the branch. Every move is a fast-forward, and "
                    "every one is checked before any of them runs. "
                    "Where main already holds the work, --sha naming "
                    "this repository's commit records it and nothing "
                    "is merged, switched or deleted.",
    )
    parser.add_argument(
        "id", help="the task id, in any case: F060 and f060 both work",
    )
    parser.add_argument(
        "--sha", action="append", metavar="REPO@SHA",
        help="a commit that did the work, once per repository; "
             "defaults to this repository's branch tip, and naming any "
             "replaces that default entirely, which is how a change "
             "spanning two repositories records both. With nothing "
             "ahead of main, this repository's commit has to be one "
             "main holds, named by its hash",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="print the same plan and touch nothing",
    )
    parser.set_defaults(run=_run_accept)
