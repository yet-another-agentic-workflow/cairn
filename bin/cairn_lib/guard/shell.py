"""The command line of the shell Claude Code runs a Bash call in.

``pkill -f`` matches a pattern against every process's command line,
and the one that matters to the guard is the shell running the call.
That line is not the call's text. Claude Code wraps the call before it
hands it to ``bash -c``; read from ``/proc/<pid>/cmdline`` of a Bash
call's own shell on 2026-10-03, it is::

    /bin/bash -c source <home>/.claude/shell-snapshots/snapshot-bash-
    <ms>-<id>.sh 2>/dev/null || true && shopt -u extglob 2>/dev/null ||
    true && { \\builtin unalias -- 'unsetenv'; \\builtin unset -f --
    'unsetenv'; } >/dev/null 2>&1 || true && eval '<call>' < /dev/null
    && pwd -P >| <tmp>/claude-<hex>-cwd

(one line; ``-c`` and the script are separate arguments, which pkill
joins with a space). The call sits inside single quotes, each of its own
``'`` written as ``'"'"'``. The ``< /dev/null`` is there for some calls
and not others — a call that redirects its own input went without it.
So a pattern can match the shell without matching the call — ``bash``,
``claude``, ``eval`` — and one anchored on the call's first word,
``^cargo``, matches the call and not the shell.

This module builds that line for a call, which is the text the guard's
pattern rule judges against. It is a model, not a reading: the parts
that change per session — the snapshot's timestamp and id, the cwd
file's hex — are stand-ins of the same shape; the shell's own name is
tried as ``/bin/bash``, ``/usr/bin/bash`` and ``bash``, because which of
them a machine's harness spawns is not in the payload; and the line is
built with and without ``< /dev/null``, because when the harness adds it
is not this module's to guess. A pattern matching any of them matches.
It refuses to look anything up: the directories are handed in.
"""

from __future__ import annotations

from dataclasses import dataclass

# How the harness may name the shell it starts. Each is tried, so an
# anchored pattern that would match one machine's spelling is caught on
# every machine.
SHELL_PROGRAMS = ("/bin/bash", "/usr/bin/bash", "bash")

# Stand-ins for the parts of the wrapper that change per session: the
# snapshot's millisecond timestamp and six-character id, and the cwd
# file's four hex digits. Same shape as the real ones, so a pattern
# written against the shape matches as it would.
_SNAPSHOT = "snapshot-bash-0000000000000-000000.sh"
_CWD_FILE = "claude-0000-cwd"

# What follows the quoted call, when anything does.
_INPUTS = ("", " < /dev/null")

_WRAPPER = (
    "{program} -c source {configuration}/shell-snapshots/{snapshot} "
    "2>/dev/null || true && shopt -u extglob 2>/dev/null || true && "
    "{{ \\builtin unalias -- 'unsetenv'; \\builtin unset -f -- "
    "'unsetenv'; }} >/dev/null 2>&1 || true && eval {call}{input} && "
    "pwd -P >| {temporary}/{cwd_file}"
)


@dataclass(frozen=True)
class Shell:
    """Where the wrapper's paths point, which differs per machine.

    Args:
        configuration: Claude Code's configuration directory, which
            holds the shell snapshots: ``~/.claude`` unless
            ``CLAUDE_CONFIG_DIR`` names another.
        temporary: the directory the harness writes the shell's final
            working directory to.
    """

    configuration: str = "/home/user/.claude"
    temporary: str = "/tmp"

    def command_lines(self, call: str) -> tuple[str, ...]:
        """The shell's command line for ``call``, once per spelling of
        the shell's own name and per ending the harness may give it."""
        return tuple(
            _WRAPPER.format(program=program,
                            configuration=self.configuration,
                            snapshot=_SNAPSHOT, call=_evaluated(call),
                            input=ending, temporary=self.temporary,
                            cwd_file=_CWD_FILE)
            for program in SHELL_PROGRAMS for ending in _INPUTS)


def _evaluated(call: str) -> str:
    """``call`` as the wrapper hands it to ``eval``: single-quoted."""
    return "'" + call.replace("'", "'\"'\"'") + "'"
