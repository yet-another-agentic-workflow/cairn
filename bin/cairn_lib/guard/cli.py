"""The ``guard`` group: what the harness refuses before it runs.

The other groups answer questions about records. This one answers a
question the harness asks on every Bash call — "may this run?" — and it
is the only group whose caller is not a person.

Three consequences shape it:

.. code-block:: yaml

    silence_is_the_answer: >-
      a call with nothing wrong prints nothing. Only a refusal has
      output, so the common case costs one exit.
    never_a_non-zero_exit: >-
      the verdict is a payload. An exit code here would collide with
      cairn's, where 2 already means "findings", and a crashing guard
      would editorialise on every unrelated command.
    the_reason_is_the_fix: >-
      one line of why, then the command to send instead, already
      relative to where the refused call was made. The agent corrects
      itself without a round trip to the maintainer.

Two rules answer, the toolchain's (``command.py``) and the
self-matching pattern's (``process_pattern.py``), and the refusal is
whichever fired first in the command. Each runs on its own, so a bug in
one is that rule's silence, not the other's. git is asked one thing,
and only on a toolchain call the guard's own checkout would refuse:
which other worktrees share the repository, so that a call in any of
them is judged and corrected against that worktree's pins. A call that
passes in the guard's own checkout never pays for it, and a listing
that fails keeps the refusal it was asked about.

The environment is read for one thing: where the wrapper Claude Code
puts around a call points on this machine, which is part of the command
line a ``pkill -f`` pattern is judged against.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from ..configuration import (Configuration, discover_root,
                             read_document)
from ..errors import CairnError
from ..exits import EXIT_OK
from ..repository import Worktrees, worktrees
from .command import Checkout, Violation, inspect
from .payload import Request, deny, read_request
from .process_pattern import (SEARCH_SECONDS, SelfMatch, Verdict,
                              self_matching)
from .shell import Shell

__all__ = ["add_group", "reason_for"]

# Why a pattern's match with the shell could not be told, as the
# refusal says it.
_DOUBTS = {
    Verdict.UNCOMPILED: "does not compile here, or pkill and pgrep "
                        "would reject it (a { opening no repeat count, "
                        "or a count above 32767)",
    Verdict.FOREIGN: "uses syntax procps reads otherwise than this "
                     "guard's Python does (a backslash before a letter, "
                     "a digit or one of < > ` ', a POSIX class, (?…), "
                     "a lazy or possessive quantifier, a ^ or $ inside "
                     "a branch)",
    Verdict.SLOW: f"took longer than {SEARCH_SECONDS:g} s to match here",
}


def add_group(groups) -> None:
    """Register this group and its commands on the top-level parser."""
    parser = groups.add_parser(
        "guard",
        help="what the harness refuses before it runs",
        description="Answer a PreToolUse hook. Reads the call on "
                    "stdin, prints a refusal on stdout, and exits 0 "
                    "either way.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_bash_command(commands)


def reason_for(refusal: Violation | SelfMatch) -> str:
    """What the model reads when a call is refused.

    Args:
        refusal: the segment that must not run, by either rule.

    Returns:
        Two lines: why, and the command to send instead. One, when no
        correction can be shown to pass.
    """
    if isinstance(refusal, SelfMatch):
        why = _why_self_matching(refusal)
    else:
        why = _why(refusal)
    if refusal.correction is None:
        return why
    return f"{why}\nRun instead: {refusal.correction}"


def _run_bash(arguments) -> int:
    """Answer one Bash call. Never fails, and never exits non-zero.

    Every failure mode is silence: this runs in front of every Bash
    call in every session, and a guard that turned its own bug into a
    refusal would be worse than no guard at all.
    """
    try:
        request = read_request(sys.stdin)
        if request is None:
            return EXIT_OK
        refusal = _first_refusal(request)
        if refusal is not None:
            print(deny(reason_for(refusal)))
    except Exception:  # noqa: BLE001  (see the docstring)
        return EXIT_OK
    return EXIT_OK


def _first_refusal(request: Request) -> Violation | SelfMatch | None:
    """Whichever rule fired earliest in the command, if either did.

    The repository root is the toolchain rule's alone, and is looked
    for inside it: a hook standing outside every repository has no pins
    to judge a call by, but a ``pkill -f`` kills its shell anywhere.
    """
    rules = (lambda: _toolchain(request, discover_root(Path.cwd())),
             lambda: self_matching(request.command, _shell(os.environ)))
    found = [refusal for refusal in map(_refusal_by, rules)
             if refusal is not None]
    return min(found, key=lambda refusal: refusal.position, default=None)


def _refusal_by(rule) -> Violation | SelfMatch | None:
    """One rule's refusal, or None when the rule itself failed.

    Each rule runs on its own: a bug in one costs that rule's verdict,
    never the other's. ``fvm flutter test; pkill -f '<a pattern the
    pattern rule trips on>'`` is still refused for its fvm.
    """
    try:
        return rule()
    except Exception:  # noqa: BLE001  (see _run_bash)
        return None


def _shell(environment) -> Shell:
    """Where the harness's wrapper points: its configuration directory,
    ``CLAUDE_CONFIG_DIR`` or ``~/.claude``, and the temporary directory
    its runtime names, ``TMPDIR`` or ``/tmp``."""
    home = environment.get("HOME", "")
    configuration = (environment.get("CLAUDE_CONFIG_DIR")
                     or f"{home}/.claude")
    temporary = environment.get("TMPDIR") or "/tmp"
    return Shell(configuration=configuration.rstrip("/"),
                 temporary=temporary.rstrip("/") or "/")


def _toolchain(request: Request, root: Path) -> Violation | None:
    """The toolchain rule, in this checkout and then in every other.

    Asked of this checkout alone first, so that a call it passes costs
    no git. A refusal asks which worktrees there are, and is answered
    again against the one the call runs in: ``fvm`` may pass there, and
    a bare ``flutter`` is corrected into that worktree's pin rather
    than this one's. A listing that cannot be had keeps the first
    refusal: the git question may let a call through or move its
    correction, never turn a refusal into silence.
    """
    pins = _pins(root)
    violation = inspect(request.command, request.cwd, root, pins)
    if violation is None:
        return None
    try:
        checkouts = _checkouts(worktrees(root), root, pins)
    except Exception:  # noqa: BLE001  (see the docstring)
        return violation
    if not checkouts:
        return violation
    return inspect(request.command, request.cwd, root, pins, checkouts)


def _checkouts(listed: Worktrees, root: Path,
               pins: tuple[Path, ...]) -> tuple[Checkout, ...]:
    """Every listed worktree, with this root and its pins placed in it.

    The hook's own pins at the same relative position, not each
    worktree's own configuration: every worktree of one repository
    declares the same pins unless a branch is moving them, and a second
    file per refused call buys only that case. Empty when no listed
    worktree holds the root, which leaves nothing to place.
    """
    if listed.holding(root) is None:
        return ()
    return tuple(
        Checkout(worktree=worktree,
                 root=listed.counterpart(root, worktree),
                 pins=tuple(listed.counterpart(pin, worktree) or pin
                            for pin in pins))
        for worktree in listed.checkouts)


def _pins(root: Path) -> tuple[Path, ...]:
    """Where this repository pins its toolchain.

    Read without the anchor ``load`` would look up: pins stay inside
    the checkout, and the anchor would be a git call on every Bash call
    whose configuration names a store beside the checkout.

    A configuration that will not parse must not turn the guard off:
    guarding against the default directories is worth more than
    guarding against none, and this is the one command that may not
    report an error — it answers a tool call, not a person. Every other
    command says what is wrong with the file, loudly, the next time one
    is run.
    """
    try:
        return Configuration.of(root, read_document(root)).toolchain_pins
    except CairnError:
        return Configuration.defaults(root).toolchain_pins


def _why_self_matching(refusal: SelfMatch) -> str:
    """The sentences naming what is wrong with a self-matching pattern."""
    opening = (f"{refusal.program} -f matches every process's full "
               f"command line")
    if refusal.verdict is not Verdict.MATCHES:
        return (f"{opening}, and the pattern '{refusal.pattern}' "
                f"{_DOUBTS[refusal.verdict]}, so it cannot be shown not "
                f"to match the shell running this call.")
    effect = ("would kill it" if refusal.program == "pkill"
              else "would list it")
    why = (f"{opening}, and '{refusal.pattern}' matches the one of the "
           f"shell running this call — Claude Code's wrapper, with the "
           f"call inside it: {refusal.program} {effect}.")
    if refusal.correction is None:
        return (f"{why} No bracketing of the pattern's letters frees "
                f"it from that line.")
    return why


def _why(violation: Violation) -> str:
    """The sentence naming what is wrong with this call."""
    if not violation.pinned:
        return (f"{violation.program} runs through fvm, never as an OS "
                f"installation.")
    where = _listed(violation.pins)
    if violation.directory is None:
        return (f"fvm runs only from {where}, and this command's "
                f"working directory cannot be established.")
    return (f"fvm runs only from {where}; this command would run "
            f"it in {violation.directory}.")


def _listed(pins: tuple[str, ...]) -> str:
    """The pinned directories, as a sentence names a set of them."""
    if len(pins) == 1:
        return pins[0]
    return f"{', '.join(pins[:-1])} or {pins[-1]}"


def _add_bash_command(commands) -> None:
    parser = commands.add_parser(
        "bash",
        help="refuse a Bash call that runs the Flutter toolchain "
             "outside its pin, or a pkill -f that matches its own shell",
        description="Read a PreToolUse payload on stdin. Prints a deny "
                    "object when the call would run fvm outside the "
                    "directories toolchain.pins names in any worktree "
                    "of the repository, flutter or dart without fvm, "
                    "or pkill -f or pgrep -f with a pattern that "
                    "matches the command line of the shell running "
                    "the call; prints nothing otherwise.",
    )
    parser.set_defaults(run=_run_bash, reads_records=False)
