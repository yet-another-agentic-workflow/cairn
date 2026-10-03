"""A ``pkill -f`` or ``pgrep -f`` whose pattern matches its own shell.

With ``-f`` the pattern is matched against every process's full command
line, and the shell running the call is one of them: the harness runs a
Bash call as a shell whose command line is the call's text, pattern and
all. A pattern that matches that text matches the shell, so ``pkill -f
"cargo test"`` kills the session's own shell along with the test run —
B109 lost its edits that way. ``pgrep -f`` only reports it, but a pid
list holding the asker is a wrong answer to whatever reads it next.

The rule, and only this one:

    refused  pkill or pgrep in command position, with ``-f`` or
             ``--full`` — alone, or in a group of short options — whose
             pattern, read as a regular expression, matches the call's
             own text
    refused  the same, with a pattern that will not compile: whether it
             matches cannot be told, and doubt is a refusal
    else     not this rule's business

Without ``-f`` the pattern is matched against the process *name*, and
the shell's is ``bash``. ``-x`` is not read: it narrows what matches,
and over-refusing costs one retry.

Python's ``re`` stands in for the POSIX extended expressions procps
compiles. They differ at the edges — ``[[:alpha:]]``, back-references —
and a pattern ``re`` will not compile is refused rather than guessed at.

The correction brackets the first literal letter or digit of the
pattern, ``"[c]argo test"``: the same expression, which no longer
matches its own text. An alternation gets the next literal bracketed
until it passes, one per branch it needs. A pattern the shell would
expand — ``"$NAME"`` — has no text to read here and passes.

Pure, like ``command.py``: a function over the command string. It uses
that module's scanner and keeps its own rule and its own refusal type.
"""

from __future__ import annotations

import re
import shlex
import warnings
from dataclasses import dataclass, replace

from .command import Segment, Word, segments

# The two programs that match a pattern against command lines.
PROGRAMS = ("pkill", "pgrep")

# What procps calls the option that matches the full command line, and
# the one that makes the match case-insensitive.
_FULL = ("f", "--full")
_IGNORE_CASE = ("i", "--ignore-case")

# Options whose value is the next word when it is not attached. Every
# other option stands alone, so a word after it is the pattern.
_SHORT_WITH_VALUE = "dgGOPstuUFrq"
_LONG_WITH_VALUE = ("--delimiter", "--pgroup", "--group", "--older",
                    "--parent", "--session", "--terminal", "--euid",
                    "--uid", "--pidfile", "--runstates", "--ns",
                    "--nslist", "--signal", "--queue", "--cgroup",
                    "--env")

# pkill's signal, written as an option of its own: ``-9``, ``-TSTP`` or
# ``-SIGTSTP``. Not a group of short options — read as one, ``-TSTP``
# would end on ``P``, which takes a value, and swallow the next word.
# Named rather than shaped, because ``-F`` and ``-G`` are options.
_SIGNAL_NAMES = ("HUP", "INT", "QUIT", "ILL", "TRAP", "ABRT", "IOT",
                 "BUS", "FPE", "KILL", "USR1", "SEGV", "USR2", "PIPE",
                 "ALRM", "TERM", "STKFLT", "CHLD", "CLD", "CONT", "STOP",
                 "TSTP", "TTIN", "TTOU", "URG", "XCPU", "XFSZ", "VTALRM",
                 "PROF", "WINCH", "IO", "POLL", "PWR", "SYS", "RTMIN",
                 "RTMAX")
_SIGNAL = re.compile(r"-(\d+|(SIG)?(" + "|".join(_SIGNAL_NAMES)
                     + r")([+-]\d+)?)")

# A variable or a substitution: ``$NAME``, ``${NAME}``, ``$(…)``. A
# ``$`` before anything else is the regular expression's end anchor.
_EXPANSION = re.compile(r"\$[\w{(]")


@dataclass(frozen=True)
class SelfMatch:
    """One call whose pattern would match the shell running it.

    Args:
        program: ``pkill`` or ``pgrep``.
        pattern: the pattern as the program would read it.
        compiles: False when the pattern would not compile here, which
            is the doubt case rather than a proven match.
        correction: the call with the pattern bracketed, or None when
            no bracketing of its letters and digits passes.
        position: which segment of the command it is, counting from 0.
    """

    program: str
    pattern: str
    compiles: bool
    correction: str | None
    position: int = 0


@dataclass(frozen=True)
class _Reading:
    """What one call's options say: whether ``-f``, whether ``-i``, and
    the pattern word."""

    full: bool
    ignore_case: bool
    pattern: Word | None


def self_matching(command: str) -> SelfMatch | None:
    """The first call in ``command`` that would match its own shell.

    Args:
        command: the shell command as the tool call spelled it; the
            text a pattern is matched against.

    Returns:
        The refusal, or None when no call in it is this rule's business.
    """
    for position, segment in enumerate(segments(command)):
        found = _judged(segment, command)
        if found is not None:
            return replace(found, position=position)
    return None


def _judged(segment: Segment, command: str) -> SelfMatch | None:
    """Whether this segment is a self-matching ``pkill``/``pgrep -f``."""
    program = segment.program
    if program is None or _name(program.text) not in PROGRAMS:
        return None
    reading = _read(segment.operands)
    pattern = reading.pattern
    if (not reading.full or pattern is None
            or not _readable(pattern, segment.source)):
        return None
    compiles, matches = _matched(pattern.text, command,
                                 reading.ignore_case)
    if not matches:
        return None
    return SelfMatch(program=_name(program.text), pattern=pattern.text,
                     compiles=compiles,
                     correction=_correction(segment, pattern,
                                            reading.ignore_case))


def _readable(pattern: Word, source: str) -> bool:
    """Whether the pattern's text is what the program will be handed.

    Not ``Word.literal``, which also counts a quoted ``*`` or ``[`` as a
    change — right for a ``cd`` target, wrong for a regular expression,
    which is made of them. What makes the text unknowable here is a
    substitution or a variable, and single quotes stop both.
    """
    written = source[pattern.start:pattern.end]
    if len(written) >= 2 and written[0] == "'" == written[-1]:
        return True
    return "`" not in pattern.text and not _EXPANSION.search(pattern.text)


def _matched(pattern: str, command: str,
             ignore_case: bool) -> tuple[bool, bool]:
    """Whether ``pattern`` compiles, and whether it matches ``command``.

    One that will not compile counts as matching: doubt is a refusal.
    Warnings are silenced because ``re`` warns about a POSIX class like
    ``[[:alpha:]]`` on stderr, and the guard says nothing on a pass.
    """
    flags = re.IGNORECASE if ignore_case else 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return True, re.search(pattern, command, flags) is not None
        except re.error:
            return False, True


def _name(program: str) -> str:
    """The program a word names, without the directory it was run from."""
    return program.rsplit("/", 1)[-1]


def _read(operands: tuple[Word, ...]) -> _Reading:
    """Walk the operands the way getopt would.

    Options may follow the pattern, as GNU getopt permutes them; ``--``
    ends them. The first word that is not an option or an option's value
    is the pattern.
    """
    letters: set[str] = set()
    pattern = None
    index = 0
    ended = False
    while index < len(operands):
        word = operands[index]
        index += 1
        if ended or not _is_option(word.text):
            pattern = pattern or word
        elif word.text == "--":
            ended = True
        elif not _SIGNAL.fullmatch(word.text):
            seen, takes_value = _option(word.text)
            letters |= seen
            index += 1 if takes_value else 0
    return _Reading(full=bool(letters & set(_FULL)),
                    ignore_case=bool(letters & set(_IGNORE_CASE)),
                    pattern=pattern)


def _is_option(text: str) -> bool:
    """Whether a word is an option rather than an operand."""
    return text.startswith("-") and text != "-"


def _option(text: str) -> tuple[set[str], bool]:
    """The options one word sets, and whether the next word is a value.

    A long option names itself; a group of short ones names each letter
    up to the first that takes a value, which takes the rest of the word
    or, when nothing is left, the next one.
    """
    if text.startswith("--"):
        name, attached, _ = text.partition("=")
        return {name}, name in _LONG_WITH_VALUE and not attached
    seen: set[str] = set()
    for offset, letter in enumerate(text[1:], start=1):
        if letter in _SHORT_WITH_VALUE:
            return seen, offset == len(text) - 1
        seen.add(letter)
    return seen, False


def _correction(segment: Segment, pattern: Word,
                ignore_case: bool) -> str | None:
    """The call with the pattern bracketed until it no longer matches.

    One bracket is enough for a plain pattern; an alternation needs one
    per branch — ``[c]argo|run`` still matches its own ``run`` — so the
    next literal is bracketed until the call passes this rule. None
    when the literals run out first, which is also the answer for a
    pattern that does not compile: no rewrite of it can be shown to
    pass.

    Bounded by the pattern's length, which is how many literals it can
    hold: the hook runs before every call, and must not be able to spin.
    """
    bracketed = pattern.text
    for _ in pattern.text:
        bracketed = _bracketed(bracketed)
        if bracketed is None:
            return None
        call = _rewritten(segment, pattern, bracketed)
        if not _matched(bracketed, call, ignore_case)[1]:
            return call
    return None


def _rewritten(segment: Segment, pattern: Word, bracketed: str) -> str:
    """The segment's call with the pattern word replaced, as written."""
    source = segment.source
    written = source[pattern.start:pattern.end]
    edited = (source[:pattern.start]
              + _quoted(written, pattern.text, bracketed)
              + source[pattern.end:])
    return replace(segment, source=edited).call


def _quoted(written: str, text: str, bracketed: str) -> str:
    """The new pattern, quoted the way the old one was written.

    Kept in the agent's own quotes when the word was one quoted string
    with nothing the quotes changed; otherwise quoted afresh, because an
    unquoted ``[c]argo`` is a glob the shell may expand.
    """
    for quote in ('"', "'"):
        if (len(written) >= 2 and written[0] == quote == written[-1]
                and written[1:-1] == text):
            return f"{quote}{bracketed}{quote}"
    return shlex.quote(bracketed)


def _bracketed(pattern: str) -> str | None:
    """``pattern`` with its first literal letter or digit as a class.

    ``[c]`` matches what ``c`` matches, and its own text does not.
    """
    index = _first_literal(pattern)
    if index is None:
        return None
    return (f"{pattern[:index]}[{pattern[index]}]"
            f"{pattern[index + 1:]}")


def _first_literal(pattern: str) -> int | None:
    """Where the first letter or digit standing for itself is.

    Skipped: an escape, which ``\\d`` makes something else; a bracket
    expression, already a class; a ``{m,n}`` bound; a ``(?…)`` group
    head.
    """
    index = 0
    while index < len(pattern):
        character = pattern[index]
        if character.isalnum():
            return index
        index = _past(pattern, index)
    return None


def _past(pattern: str, index: int) -> int:
    """Where the construct starting at ``index`` ends."""
    character = pattern[index]
    if character == "\\":
        return index + 2
    if character == "[":
        return _class_end(pattern, index)
    if character == "{":
        return _after(pattern, "}", index)
    if pattern.startswith("(?", index):
        return _after(pattern, ")", index)
    return index + 1


def _class_end(pattern: str, index: int) -> int:
    """Past the ``]`` closing the bracket expression opened at ``index``.

    A ``]`` first in the class, after an optional ``^``, is a member.
    """
    inner = index + 1
    if pattern.startswith("^", inner):
        inner += 1
    if pattern.startswith("]", inner):
        inner += 1
    return _after(pattern, "]", inner)


def _after(pattern: str, closing: str, index: int) -> int:
    """Past the next ``closing`` from ``index``, or the end."""
    found = pattern.find(closing, index)
    return len(pattern) if found < 0 else found + 1
