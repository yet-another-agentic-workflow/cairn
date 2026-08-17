"""Both directions of the harness's hook contract, in one place.

A ``PreToolUse`` hook is handed one JSON object on stdin and answers on
stdout. Keeping the reading and the rendering here is what lets
``command.py`` be a function over two strings: it never sees a dict, and
a change to the harness's shape lands in one module.

The contract, as this repository relies on it:

.. code-block:: json

    {"tool_name": "Bash",
     "cwd": "/home/…/keepclone",
     "tool_input": {"command": "fvm flutter test"}}

and, to refuse:

.. code-block:: json

    {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                            "permissionDecision": "deny",
                            "permissionDecisionReason": "…"}}

**Reading never raises.** Input that is not a Bash call with a command
in it — a different tool, malformed JSON, an empty stream — is not an
error here; it is a call this guard has no opinion about, and the answer
to those is silence.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import IO

# The only tool this guard inspects.
BASH_TOOL = "Bash"

# What the harness calls the event, echoed back in the answer.
HOOK_EVENT = "PreToolUse"


@dataclass(frozen=True)
class Request:
    """One Bash call, as much of it as this guard reads."""

    command: str
    cwd: str | None


def read_request(stream: IO[str]) -> Request | None:
    """The Bash call on this stream, or None when there is not one.

    Args:
        stream: the hook's stdin.

    Returns:
        The command and the working directory the harness reported, or
        None for any input this guard has no opinion about: another
        tool, JSON that does not parse, a payload without a command.
    """
    try:
        payload = json.loads(stream.read())
    except (ValueError, OSError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("tool_name") != BASH_TOOL:
        return None
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    if not isinstance(command, str) or not command.strip():
        return None
    cwd = payload.get("cwd")
    return Request(command=command,
                   cwd=cwd if isinstance(cwd, str) else None)


def deny(reason: str) -> str:
    """The answer that refuses the call, as one line of JSON.

    Args:
        reason: what the model reads — why it was refused, and the
            command to send instead.

    Returns:
        The payload to print on stdout. The process still exits 0: the
        verdict is the object, so that this command's exit codes keep
        meaning what they mean everywhere else in cairn.
    """
    return json.dumps({
        "hookSpecificOutput": {
            "hookEventName": HOOK_EVENT,
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        },
    })
