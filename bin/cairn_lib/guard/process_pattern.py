"""A ``pkill -f`` or ``pgrep -f`` whose pattern matches its own shell.

With ``-f`` the pattern is matched against every process's full command
line, and the shell running the call is one of them. That shell's
command line holds the call — pattern and all — inside the wrapper
Claude Code puts around it (``shell.py``), so ``pkill -f "cargo test"``
kills the session's own shell along with the test run; B109 lost its
edits that way. ``pgrep -f`` only reports it, but a pid list holding the
asker is a wrong answer to whatever reads it next.

The rule, and only this one:

    refused  pkill or pgrep in command position, with ``-f`` or
             ``--full`` — alone, in a group of short options, or as a
             prefix getopt would take — whose pattern, read as a
             regular expression, matches the shell's command line
    refused  the same, where that cannot be told: a pattern that will
             not compile — here, or in procps, which rejects a ``{``
             opening no bound and a repeat count above 32767 — one
             written in syntax procps reads otherwise, or one whose
             search runs past its bound. Doubt is a refusal, and it
             carries no correction
    else     not this rule's business

Without ``-f`` the pattern is matched against the process *name*, and
the shell's is ``bash``. ``-x`` is not read: it narrows what matches,
and over-refusing costs one retry.

Python's ``re`` stands in for the POSIX extended expressions procps
compiles with glibc. Where the two read the same text differently — a
backslash before a letter or digit (``\\d``, ``\\b``, ``\\1``) or before
one of ``< > ` '`` (GNU's word and buffer anchors), anything but a plain
member inside a bracket expression (``[[:alpha:]]``, a backslash,
``&&``), ``(?…)``, a lazy or possessive quantifier, a ``^`` not first
or a ``$`` not last in its branch — the pattern is not compiled at all,
and is refused as doubt.

The correction brackets the first literal letter or digit of each
top-level branch, ``"[c]argo test"``, ``'[b]uild|[t]est'``: the same
expression, which no longer matches its own text. It is offered only
when the corrected call passes this rule against the same model of the
shell; a pattern no bracketing frees — ``bash``, ``^/bin/bash`` — gets
none. A pattern the shell would expand — ``"$NAME"`` — has no text to
read here and passes.

Pure but for one thing: a function over the command string and the
shell's model, using ``command.py``'s scanner; each search runs under
``deadline.bounded``, because a pattern can backtrack for minutes and
this runs before every Bash call.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, replace
from enum import Enum
from typing import Iterator

from .command import Segment, Word, segments
from .deadline import Expired, bounded
from .shell import Shell

# The two programs that match a pattern against command lines.
PROGRAMS = ("pkill", "pgrep")

# How long one search may run. Two searches at most per call, the
# verdict and the correction's check: the guard stays well under a
# second whatever the pattern.
SEARCH_SECONDS = 0.2

# What the two options this rule reads are called, long, and the short
# letters that stand for them.
_FULL = "full"
_IGNORE_CASE = "ignore-case"
_SHORT_NAMES = {"f": _FULL, "i": _IGNORE_CASE}

# Short options whose value is the rest of the word or the next one.
# Every other letter stands alone, so a word after it is the pattern.
_SHORT_WITH_VALUE = "dgGOPstuUFrq"

# Every long option of procps-ng 3.3.17, and the ones 4.x added that
# take a value, by whether they take one. getopt takes an unambiguous
# prefix of any of them, so ``--fu`` is ``--full``.
_LONG_OPTIONS = {
    "cgroup": True, "count": False, "delimiter": True, "echo": False,
    "env": True, "euid": True, "exact": False, "full": False,
    "group": True, "help": False, "ignore-case": False,
    "inverse": False, "lightweight": False, "list-full": False,
    "list-name": False, "logpidfile": False, "newest": False,
    "ns": True, "nslist": True, "older": True, "oldest": False,
    "parent": True, "pgroup": True, "pidfile": True, "queue": True,
    "runstates": True, "session": True, "signal": True,
    "terminal": True, "uid": True, "version": False,
}

# pkill's signal, written as an option of its own: ``-9``, ``-TSTP``,
# ``-sigtstp``, ``-int``. procps takes the first such word anywhere on
# the line, case-insensitively, before getopt reads the rest. Named
# rather than shaped, because ``-F`` and ``-G`` are options.
_SIGNAL_NAMES = ("HUP", "INT", "QUIT", "ILL", "TRAP", "ABRT", "IOT",
                 "BUS", "FPE", "KILL", "USR1", "SEGV", "USR2", "PIPE",
                 "ALRM", "TERM", "STKFLT", "CHLD", "CLD", "CONT", "STOP",
                 "TSTP", "TTIN", "TTOU", "URG", "XCPU", "XFSZ", "VTALRM",
                 "PROF", "WINCH", "IO", "POLL", "PWR", "SYS", "RTMIN",
                 "RTMAX")
_SIGNAL = re.compile(r"-(\d+|(SIG)?(" + "|".join(_SIGNAL_NAMES)
                     + r")([+-]\d+)?)", re.IGNORECASE)

# A variable or a substitution: ``$NAME``, ``${NAME}``, ``$(…)``. A
# ``$`` before anything else is the regular expression's end anchor.
_EXPANSION = re.compile(r"\$[\w{(]")

# After a backslash, what glibc reads as an anchor — the start and end
# of a word, of the text — and Python as the character itself. A
# backslash before a letter or digit differs too, and is read apart.
_GNU_ANCHORS = "<>`'"

# Inside a bracket expression, what Python reserves for set operations
# and warns about; POSIX reads each as two members.
_SET_OPERATIONS = ("--", "&&", "~~", "||")

# glibc's RE_DUP_MAX. A ``{m,n}`` counting past it is one regcomp
# rejects, so pkill stops with an error; Python compiles it.
_REPEAT_LIMIT = 32767

# A bound in any form ``re`` takes as one: ``{m}``, ``{m,}``, ``{,n}``,
# ``{m,n}``. Any other ``{`` is a character to it, and what follows is
# read as more pattern; glibc takes the same forms, and rejects the
# rest.
_BOUND = re.compile(r"\{(?=[\d,])(\d*)(?:,(\d*))?\}")

# What ``re.compile`` raises for a pattern it will not take: its own
# error, a repeat count past its maximum, a nesting past the stack.
_UNCOMPILABLE = (re.error, OverflowError, RecursionError)

# The quantifiers but a bound. A ``?`` or ``+`` after one, or after a
# bound, makes it lazy or possessive in Python; in POSIX it is a second
# quantifier.
_QUANTIFIERS = "*+?"


class Verdict(Enum):
    """What can be told about a pattern and the shell's command line."""

    MATCHES = "matches"
    CLEAR = "clear"
    UNCOMPILED = "does not compile"
    FOREIGN = "is read otherwise by procps"
    SLOW = "ran past its bound"


@dataclass(frozen=True)
class SelfMatch:
    """One call whose pattern would, or may, match the shell running it.

    Args:
        program: ``pkill`` or ``pgrep``.
        pattern: the pattern as the program would read it.
        verdict: ``MATCHES`` when the match is proven, otherwise the
            reason it could not be told.
        correction: the call with the pattern bracketed, or None when
            the match is in doubt or no bracketing frees it.
        position: which segment of the command it is, counting from 0.
    """

    program: str
    pattern: str
    verdict: Verdict
    correction: str | None
    position: int = 0


@dataclass(frozen=True)
class _Reading:
    """What one call's options say: whether ``-f``, whether ``-i``, and
    the pattern word."""

    full: bool
    ignore_case: bool
    pattern: Word | None


def self_matching(command: str,
                  shell: Shell = Shell()) -> SelfMatch | None:
    """The first call in ``command`` that would match its own shell.

    Args:
        command: the shell command as the tool call spelled it.
        shell: where the wrapper around it points on this machine.

    Returns:
        The refusal, or None when no call in it is this rule's business.
    """
    for position, segment in enumerate(segments(command)):
        found = _judged(segment, command, shell)
        if found is not None:
            return replace(found, position=position)
    return None


def _judged(segment: Segment, command: str,
            shell: Shell) -> SelfMatch | None:
    """Whether this segment is a self-matching ``pkill``/``pgrep -f``."""
    program = segment.program
    if program is None or _name(program.text) not in PROGRAMS:
        return None
    name = _name(program.text)
    reading = _read(name, segment.operands)
    pattern = reading.pattern
    if (not reading.full or pattern is None
            or not _readable(pattern, segment.source)):
        return None
    verdict = _verdict(pattern.text, shell.command_lines(command),
                       reading.ignore_case)
    if verdict is Verdict.CLEAR:
        return None
    correction = None
    if verdict is Verdict.MATCHES:
        correction = _correction(segment, pattern, reading.ignore_case,
                                 shell)
    return SelfMatch(program=name, pattern=pattern.text, verdict=verdict,
                     correction=correction)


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


def _verdict(pattern: str, lines: tuple[str, ...],
             ignore_case: bool) -> Verdict:
    """Whether ``pattern`` matches any of ``lines``, or why it is unknown.

    ``DOTALL`` because glibc's ``.`` matches a newline, and a call
    spans lines. A foreign pattern is never compiled, which is also
    what keeps ``re``'s warnings about such patterns off stderr.
    """
    if _foreign(pattern):
        return Verdict.FOREIGN
    if _glibc_rejects_a_brace(pattern):
        return Verdict.UNCOMPILED
    flags = re.DOTALL | (re.IGNORECASE if ignore_case else 0)
    try:
        compiled = re.compile(pattern, flags)
    except _UNCOMPILABLE:
        return Verdict.UNCOMPILED
    try:
        with bounded(SEARCH_SECONDS):
            found = any(compiled.search(line) for line in lines)
    except Expired:
        return Verdict.SLOW
    return Verdict.MATCHES if found else Verdict.CLEAR


def _foreign(pattern: str) -> bool:
    """Whether procps would read ``pattern`` other than ``re`` does."""
    if _anchor_inside_a_branch(pattern):
        return True
    for index, end in _constructs(pattern):
        character = pattern[index]
        following = pattern[index + 1:index + 2]
        if character == "\\" and _foreign_escape(following):
            return True
        if character == "(" and following == "?":
            return True
        if (_quantifier(pattern, index, end)
                and pattern[end:end + 1] in ("?", "+")):
            return True
        if character == "[" and _foreign_class(pattern, index):
            return True
    return False


def _anchor_inside_a_branch(pattern: str) -> bool:
    """Whether a ``^`` is not first in its branch, or a ``$`` not last.

    glibc holds such an anchor at a newline the match has crossed —
    ``a.^b`` matches ``a``, newline, ``b`` — and ``re`` without
    ``MULTILINE`` never does. A ``$`` is the ``^`` of the pattern read
    backwards, with the parentheses swapped.
    """
    pieces = [pattern[index:end] for index, end in _constructs(pattern)]
    return (_after_a_character(pieces, "^", "(", ")")
            or _after_a_character(pieces[::-1], "$", ")", "("))


def _after_a_character(pieces: list[str], anchor: str, opening: str,
                       closing: str) -> bool:
    """Whether, reading ``pieces`` in order, an ``anchor`` follows
    anything that may match a character in its own branch.

    A branch inside a group starts where the group did. What follows a
    closed group is taken as past a character, whatever the group held.
    """
    at_edge = True
    edges_of_open_groups: list[bool] = []
    for piece in pieces:
        if piece == anchor and not at_edge:
            return True
        if piece == opening:
            edges_of_open_groups.append(at_edge)
        elif piece == "|":
            at_edge = (edges_of_open_groups[-1]
                       if edges_of_open_groups else True)
        elif piece == closing:
            edges_of_open_groups = edges_of_open_groups[:-1]
            at_edge = False
        elif piece != anchor:
            at_edge = False
    return False


def _quantifier(pattern: str, index: int, end: int) -> bool:
    """Whether the construct from ``index`` to ``end`` repeats what is
    before it: one of ``*+?``, or a bound. A ``{`` opening no bound is
    a construct one character long, and a character."""
    if pattern[index] == "{":
        return end - index > 1
    return pattern[index] in _QUANTIFIERS


def _foreign_escape(escaped: str) -> bool:
    """Whether a backslash before ``escaped`` means something else to
    glibc than to ``re``."""
    return escaped.isalnum() or (escaped != "" and escaped in _GNU_ANCHORS)


def _foreign_class(pattern: str, index: int) -> bool:
    """Whether the bracket expression at ``index`` holds more than plain
    members and ranges.

    A ``[`` first in it is a nested set to ``re``; ``[:``, ``[.`` and
    ``[=`` open a POSIX class, a collating symbol or an equivalence
    class; a backslash escapes for ``re`` and is a member for POSIX. An
    expression that never closes runs to the end of the pattern.
    """
    closing = _closing_bracket(pattern, index)
    body = pattern[index + 1:len(pattern) if closing is None else closing]
    return (body.startswith("[") or "\\" in body
            or any(f"[{mark}" in body for mark in ":.=")
            or any(operation in body for operation in _SET_OPERATIONS))


def _glibc_rejects_a_brace(pattern: str) -> bool:
    """Whether a ``{`` outside a bracket expression is one glibc will
    not compile, though ``re`` does.

    To ``re`` a ``{`` opening no bound — ``x{``, ``x{a}``, ``x{ 1}`` —
    is a character; to glibc's ERE it opens an interval, and one that is
    not well formed fails regcomp. So does a bound counting past
    ``RE_DUP_MAX``.
    """
    for index, end in _constructs(pattern):
        if pattern[index] != "{":
            continue
        bound = _BOUND.fullmatch(pattern, index, end)
        if bound is None or any(int(count) > _REPEAT_LIMIT
                                for count in bound.groups() if count):
            return True
    return False


def _name(program: str) -> str:
    """The program a word names, without the directory it was run from."""
    return program.rsplit("/", 1)[-1]


def _read(program: str, operands: tuple[Word, ...]) -> _Reading:
    """Walk the operands the way pkill and getopt would.

    pkill takes its signal word out first. Options may follow the
    pattern, as GNU getopt permutes them; ``--`` ends them. The first
    word that is not an option or an option's value is the pattern.
    """
    words = _without_signal(operands) if program == "pkill" else operands
    names: set[str] = set()
    pattern = None
    index = 0
    ended = False
    while index < len(words):
        word = words[index]
        index += 1
        if ended or not _is_option(word.text):
            pattern = pattern or word
        elif word.text == "--":
            ended = True
        else:
            seen, takes_value = _option(word.text)
            names |= seen
            index += 1 if takes_value else 0
    return _Reading(full=_FULL in names,
                    ignore_case=_IGNORE_CASE in names, pattern=pattern)


def _without_signal(operands: tuple[Word, ...]) -> tuple[Word, ...]:
    """The operands without the first word naming a signal.

    Not a group of short options: read as one, ``-TSTP`` would end on
    ``P``, which takes a value, and swallow the next word.
    """
    for index, word in enumerate(operands):
        if _SIGNAL.fullmatch(word.text):
            return operands[:index] + operands[index + 1:]
    return operands


def _is_option(text: str) -> bool:
    """Whether a word is an option rather than an operand."""
    return text.startswith("-") and text != "-"


def _option(text: str) -> tuple[set[str], bool]:
    """The options one word sets, by long name, and whether the next
    word is a value.

    A group of short ones names each letter up to the first that takes
    a value, which takes the rest of the word or, when nothing is left,
    the next one.
    """
    if text.startswith("--"):
        return _long_option(text[2:])
    seen: set[str] = set()
    for offset, letter in enumerate(text[1:], start=1):
        if letter in _SHORT_WITH_VALUE:
            return seen, offset == len(text) - 1
        if letter in _SHORT_NAMES:
            seen.add(_SHORT_NAMES[letter])
    return seen, False


def _long_option(written: str) -> tuple[set[str], bool]:
    """A long option as getopt resolves it: exactly, or by a prefix only
    one option has. An ambiguous or unknown one makes pkill stop with a
    usage error, so it names nothing and takes no value."""
    prefix, attached, _ = written.partition("=")
    if prefix in _LONG_OPTIONS:
        named = [prefix]
    else:
        named = [name for name in _LONG_OPTIONS if name.startswith(prefix)]
    if len(named) != 1:
        return set(), False
    return {named[0]}, _LONG_OPTIONS[named[0]] and not attached


def _correction(segment: Segment, pattern: Word, ignore_case: bool,
                shell: Shell) -> str | None:
    """The call with each branch of the pattern bracketed once.

    None when a branch has no literal to bracket, or when the corrected
    call would still match the shell — ``[b]ash`` matches ``/bin/bash``
    — or cannot be shown not to: a correction is a command the agent
    sends unread, and one that kills its shell is worse than none.
    """
    bracketed = _bracketed(pattern.text)
    if bracketed is None:
        return None
    call = _rewritten(segment, pattern, bracketed)
    verdict = _verdict(bracketed, shell.command_lines(call), ignore_case)
    return call if verdict is Verdict.CLEAR else None


def _rewritten(segment: Segment, pattern: Word, bracketed: str) -> str:
    """The segment's call with the pattern word replaced, as written.

    The words keep their places in the edited source: the edit is past
    the program word, and only what is in front of it is read again.
    """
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
    """``pattern`` with the first literal letter or digit of each
    top-level branch as a class, or None when a branch has none.

    ``[c]`` matches what ``c`` matches, and its own text does not. A
    branch is bracketed from the last one back, so the places found in
    the original stay where they were.
    """
    edited = pattern
    for start, end in reversed(_branches(pattern)):
        index = _first_literal(pattern, start, end)
        if index is None:
            return None
        edited = f"{edited[:index]}[{edited[index]}]{edited[index + 1:]}"
    return edited


def _branches(pattern: str) -> list[tuple[int, int]]:
    """Where each alternative outside every group starts and ends."""
    found: list[tuple[int, int]] = []
    start = 0
    depth = 0
    index = 0
    while index < len(pattern):
        character = pattern[index]
        if character == "(":
            depth += 1
        elif character == ")":
            depth = max(depth - 1, 0)
        elif character == "|" and depth == 0:
            found.append((start, index))
            start = index + 1
        index = _past(pattern, index)
    found.append((start, len(pattern)))
    return found


def _first_literal(pattern: str, start: int, end: int) -> int | None:
    """Where the first letter or digit standing for itself is, between
    ``start`` and ``end``.

    Skipped: an escape, a bracket expression, already a class, and a
    ``{m,n}`` bound, whose digits count repetitions.
    """
    index = start
    while index < end:
        if pattern[index].isalnum():
            return index
        index = _past(pattern, index)
    return None


def _constructs(pattern: str) -> Iterator[tuple[int, int]]:
    """Where each construct of ``pattern`` starts and ends, in order:
    an escape, a bracket expression, a bound, or one character."""
    index = 0
    while index < len(pattern):
        end = _past(pattern, index)
        yield index, end
        index = end


def _past(pattern: str, index: int) -> int:
    """Where the construct starting at ``index`` ends."""
    character = pattern[index]
    if character == "\\":
        return index + 2
    if character == "[":
        return _class_end(pattern, index)
    bound = _BOUND.match(pattern, index) if character == "{" else None
    return bound.end() if bound else index + 1


def _class_end(pattern: str, index: int) -> int:
    """Past the ``]`` closing the bracket expression opened at ``index``,
    or the end of the pattern when none does."""
    closing = _closing_bracket(pattern, index)
    return len(pattern) if closing is None else closing + 1


def _closing_bracket(pattern: str, index: int) -> int | None:
    """Where the ``]`` closing the bracket expression opened at
    ``index`` is, or None when it never closes.

    A ``]`` first in the class, after an optional ``^``, is a member.
    """
    inner = index + 1
    if pattern.startswith("^", inner):
        inner += 1
    if pattern.startswith("]", inner):
        inner += 1
    found = pattern.find("]", inner)
    return None if found < 0 else found
