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
"""

from __future__ import annotations

import sys
from pathlib import Path

from ..configuration import Configuration, discover_root, load
from ..errors import CairnError
from ..exits import EXIT_OK
from .command import Violation, inspect
from .payload import deny, read_request

__all__ = ["add_group", "reason_for"]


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


def reason_for(violation: Violation) -> str:
    """What the model reads when a call is refused.

    Args:
        violation: the segment that must not run.

    Returns:
        Two lines: why, and the command to send instead.
    """
    return f"{_why(violation)}\nRun instead: {violation.correction}"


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
        root = discover_root(Path.cwd())
        violation = inspect(request.command, request.cwd, root,
                            _pins(root))
        if violation is not None:
            print(deny(reason_for(violation)))
    except Exception:  # noqa: BLE001  (see the docstring)
        return EXIT_OK
    return EXIT_OK


def _pins(root: Path) -> tuple[Path, ...]:
    """Where this repository pins its toolchain.

    A configuration that will not parse must not turn the guard off:
    guarding against the default directories is worth more than
    guarding against none, and this is the one command that may not
    report an error — it answers a tool call, not a person. Every other
    command says what is wrong with the file, loudly, the next time one
    is run.
    """
    try:
        return load(root).toolchain_pins
    except CairnError:
        return Configuration.defaults(root).toolchain_pins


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
             "outside its pin",
        description="Read a PreToolUse payload on stdin. Prints a deny "
                    "object when the call would run fvm outside the "
                    "directories toolchain.pins names, or flutter or "
                    "dart without fvm; prints nothing otherwise.",
    )
    parser.set_defaults(run=_run_bash, reads_records=False)
