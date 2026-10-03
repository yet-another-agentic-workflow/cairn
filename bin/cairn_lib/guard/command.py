"""What a shell command would run, and where it would run it.

The whole analysis is a pure function over a command string, the working
directory the harness reported, the repository root and the directories
that repository pins its toolchain in — no disk, no git, no
environment. That is what lets the table of shapes in
``bin/tests/test_guard.py`` be the specification.

The Flutter toolchain's rules, three and no fourth:

    fvm      may run only with an effective working directory inside a
             pin, because that is where the Flutter SDK pin lives.
             Which directories those are is the project's answer,
             ``toolchain.pins`` in its configuration; this module is
             handed the list and never looks for it. A pin of any
             checkout of the repository counts, when the caller hands
             the checkouts in: every worktree carries the same packages.
    flutter  may not run at all in command position, nor may ``dart``:
             the pin is not optional, and ``fvm flutter`` is one word
             ``fvm`` with ``flutter`` as its argument, so this never
             sees the pinned form.
    else     not this guard's business.

Either refusal is phrased and corrected in the checkout the call runs
in, when the caller has handed the checkouts in: a bare ``flutter`` in
another worktree is sent to that worktree's pin, not this one's.

Only the **first word of a segment** decides, so ``grep -rn "flutter
test" doc/`` and ``echo "run dart format"`` pass. A guard that rejected
reading would be turned off within a day, and then it would guard
nothing.

On doubt the answer is a violation. A command whose effective directory
cannot be established — ``cd $TARGET``, a substitution, a shell whose
own directory the payload does not report — is rejected, because a guard
that any drifted shell walks past does not stop the pattern. The cost is
one retry, and the rejection carries the command to send instead.

The scanner — :func:`segments` and :class:`Word` — is shared with the
guard's other rule, ``process_pattern.py``; the rules are this
module's.
"""

from __future__ import annotations

import posixpath
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

# The program that must run from a pinned directory, and the two that
# must not run unpinned wherever they are.
PINNED_PROGRAM = "fvm"
UNPINNED_PROGRAMS = ("flutter", "dart")

# Where one command ends and the next begins. Longest first, so that
# ``&&`` is never read as ``&`` twice.
_OPERATORS = ("&&", "||", ";;", ";", "|", "&", "\n")

# What makes a word something other than the literal text it shows:
# a substitution, a variable, a home shortcut or a glob. A ``cd`` onto
# one of these moves the working directory somewhere unknown.
_EXPANSIONS = ("$", "`", "~", "*", "?", "[")

# Words that stand in front of a command without being one: the shell's
# own, and the wrappers that run what follows them. Without these,
# ``time fvm flutter test`` would read as a call to ``time`` and pass.
PREFIX_WORDS = ("time", "do", "then", "else", "elif", "!", "exec",
                "command", "env", "nohup")

# A leading ``NAME=value``, which is a prefix to a command rather than
# the command. ``FVM_HOME=/opt fvm flutter test`` runs fvm.
_ASSIGNMENT_CHARACTERS = ("abcdefghijklmnopqrstuvwxyz"
                          "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                          "0123456789_")


@dataclass(frozen=True)
class Word:
    """One word of a command, and whether the shell would change it.

    ``start`` is where the word begins in the segment's source, which is
    what lets a rejection quote the call back with the pin inserted
    rather than rebuild it from these words and lose the quoting the
    agent wrote. ``end`` is where it stops, so one word of the call can
    be replaced as it was written, quotes and all.
    """

    text: str
    literal: bool
    start: int = 0
    end: int = 0


@dataclass(frozen=True)
class Segment:
    """One command in a list of them, with the source it was cut from."""

    words: tuple[Word, ...]
    source: str

    @property
    def call(self) -> str:
        """The source from the program word on, as it was written.

        What runs, without the prefixes in front of it and without the
        parenthesis a subshell closed on — neither belongs in a
        correction the agent is meant to send back unchanged.
        """
        program = self.program
        if program is None:
            return self.source
        return self.source[program.start:].strip().rstrip(")").strip()

    @property
    def program(self) -> Word | None:
        """The word that names what runs, past everything in front of it."""
        called = self._called
        return called[0] if called else None

    @property
    def operands(self) -> tuple[Word, ...]:
        """Everything after the program word, minus a trailing ``)``.

        Only the shell's own: a quoted ``')'`` is an argument, and as a
        ``pkill -f`` pattern glibc reads it as the character.
        """
        return tuple(word for word in self._called[1:]
                     if not self._is_bare(word, ")"))

    @property
    def _called(self) -> tuple[Word, ...]:
        """The words from the program on, with the prefixes dropped.

        A prefix is not the command: ``time fvm flutter test`` runs fvm,
        and ``do dart format "$f"`` inside a loop runs dart. A quoted
        ``')'`` is a command, named ``)``.
        """
        remaining = list(self.words)
        while remaining and self._in_front(remaining[0]):
            remaining.pop(0)
        return tuple(remaining)

    def _in_front(self, word: Word) -> bool:
        """Whether ``word`` stands in front of the command: a subshell's
        parenthesis, or a prefix."""
        return (self._is_bare(word, "(") or self._is_bare(word, ")")
                or _is_prefix(word))

    @property
    def opens(self) -> int:
        """How many subshells this segment opens."""
        return sum(1 for word in self.words if self._is_bare(word, "("))

    @property
    def closes(self) -> int:
        """How many subshells this segment closes."""
        return sum(1 for word in self.words if self._is_bare(word, ")"))

    def _is_bare(self, word: Word, parenthesis: str) -> bool:
        """Whether ``word`` is the shell's own parenthesis, written as
        nothing else: ``')'``, ``")"`` and ``\\)`` share its text and
        are arguments."""
        return self.source[word.start:word.end] == parenthesis


@dataclass(frozen=True)
class Violation:
    """One segment that must not run, and what it should have been.

    Args:
        program: the word that decided — ``fvm``, ``flutter`` or
            ``dart``.
        pinned: True when the program was ``fvm`` in the wrong place,
            False when the Flutter toolchain ran outside the pin. The
            two need different sentences.
        directory: the effective working directory as the repository
            names it, or None when it could not be established.
        pins: every directory the toolchain may run from, as the
            repository names them, in the order it declared them. The
            refusal names them all, because the one the correction
            picked is not always the one the agent wanted.
        correction: the whole command to send instead, already relative
            to where the next call will start.
        position: which segment of the command it is, counting from 0,
            so that the guard's rules can agree on which refusal came
            first.
    """

    program: str
    pinned: bool
    directory: str | None
    pins: tuple[str, ...]
    correction: str
    position: int = 0


@dataclass(frozen=True)
class Checkout:
    """One working tree of the repository, as the toolchain rule sees it.

    Args:
        worktree: the top of the working tree; a directory is in this
            checkout when it is at or below it, and in the deepest
            checkout that holds it.
        root: where the repository's configuration sits in it, which a
            refusal names directories against.
        pins: the project's pins, placed in this checkout, in the order
            the project declared them.
    """

    worktree: Path
    root: Path
    pins: tuple[Path, ...]


def inspect(command: str, cwd: str | None, root: Path,
            pins: tuple[Path, ...],
            checkouts: tuple[Checkout, ...] = ()) -> Violation | None:
    """The first thing in ``command`` that must not run, if there is one.

    Args:
        command: the shell command as the tool call spelled it.
        cwd: the working directory the harness reported, or None when it
            reported none.
        root: the repository root, which a refusal names directories
            against.
        pins: the directories the toolchain may run from, absolute and
            in the order the project declared them. The first is where
            a correction sends a call that is in none of them.
        checkouts: every working tree of the repository, when the caller
            has asked. A directory in one of them is judged against that
            checkout's pins, named against its root, and corrected
            towards its pins; one in none of them, or unknown, against
            ``root`` and ``pins``. Empty, ``root`` alone.

    Returns:
        The violation to answer with, or None when nothing in the
        command is this guard's business.
    """
    own = Checkout(worktree=root, root=root, pins=pins)
    start = _known_directory(cwd)
    directory = start
    stack: list[PurePosixPath | None] = []
    for position, segment in enumerate(segments(command)):
        for _ in range(segment.opens):
            stack.append(directory)
        program = segment.program
        if program is not None:
            checkout = _checkout_of(directory, checkouts, own)
            violation = _violation(segment, program, directory, start,
                                   checkout)
            if violation is not None:
                return replace(violation, position=position)
            if program.text == "cd":
                directory = _moved(directory, segment.operands)
        for _ in range(segment.closes):
            directory = stack.pop() if stack else directory
    return None


def segments(command: str) -> tuple[Segment, ...]:
    """Cut a command line into the commands it would run, in order.

    Splits on ``&&``, ``||``, ``;``, ``|``, ``&`` and newlines outside
    quotes, keeps ``(`` and ``)`` as words of their own, and drops
    heredoc bodies — those are data the command hands to a program, not
    commands this shell runs.

    Args:
        command: the shell command as the tool call spelled it.

    Returns:
        One segment per command, empty ones dropped.
    """
    return tuple(_cut(_without_heredoc_bodies(command)))


def _checkout_of(directory: PurePosixPath | None,
                 checkouts: tuple[Checkout, ...],
                 own: Checkout) -> Checkout:
    """The checkout a directory is judged in: the deepest holding it.

    A nested worktree sits inside the main checkout too, and its files
    are its own. An unknown directory, or one no checkout holds, is
    judged as it always was, in the repository the guard was asked in.
    """
    if directory is None:
        return own
    holding = [checkout for checkout in checkouts
               if _holds(_posix(checkout.worktree), directory)]
    return max(holding, key=lambda checkout: len(checkout.worktree.parts),
               default=own)


def _violation(segment: Segment, program: Word,
               directory: PurePosixPath | None,
               start: PurePosixPath | None,
               checkout: Checkout) -> Violation | None:
    """Whether this segment's program may run where it would run."""
    if program.text == PINNED_PROGRAM:
        if _pin_holding(directory, checkout.pins) is not None:
            return None
        return _refused(segment, program, directory, start, checkout,
                        pinned=True)
    if program.text in UNPINNED_PROGRAMS:
        return _refused(segment, program, directory, start, checkout,
                        pinned=False)
    return None


def _refused(segment: Segment, program: Word,
             directory: PurePosixPath | None,
             start: PurePosixPath | None, checkout: Checkout,
             pinned: bool) -> Violation:
    """One refusal, with the command that would have been right."""
    return Violation(
        program=program.text,
        pinned=pinned,
        directory=_named(directory, checkout.root),
        pins=tuple(_named(_posix(pin), checkout.root)
                   for pin in checkout.pins),
        correction=_correction(segment, not pinned, directory, start,
                               checkout.pins),
    )


def _correction(segment: Segment, insert_pin: bool,
                directory: PurePosixPath | None,
                start: PurePosixPath | None,
                pins: tuple[Path, ...]) -> str:
    """The command to send instead, from where the next call starts.

    The prefix follows the harness's working directory rather than the
    segment's, because that is where the agent will send this from: a
    call already made from a pin needs no ``cd``, and one made from
    ``backend/`` needs a different one than from the root.
    """
    command = segment.call
    if insert_pin:
        command = f"{PINNED_PROGRAM} {command}"
    prefix = _reach(_target(directory, start, pins), start)
    return command if prefix is None else f"cd {prefix} && {command}"


def _target(directory: PurePosixPath | None,
            start: PurePosixPath | None,
            pins: tuple[Path, ...]) -> PurePosixPath:
    """Which pin the correction sends the call to.

    The pin the command would already have run in — ``cd mobile &&
    flutter test`` belongs in ``mobile/``, not wherever the list starts.
    Failing that, the pin the shell is already standing in. Failing
    that, the first the project declared: a call that names no package
    has to be sent somewhere, and one runnable command beats a choice
    the agent has to make before it can retry. The other pins are in
    the refusal.
    """
    holding = _pin_holding(directory, pins) or _pin_holding(start, pins)
    return _posix(holding if holding is not None else pins[0])


def _reach(target: PurePosixPath,
           start: PurePosixPath | None) -> str | None:
    """How to get to ``target`` from where the call was made.

    Returns:
        The argument for ``cd``, or None when the call was already made
        in ``target`` itself.
    """
    if start is None:
        return target.as_posix()
    if start == target:
        return None
    return posixpath.relpath(target.as_posix(), start.as_posix())


def _known_directory(cwd: str | None) -> PurePosixPath | None:
    """The reported working directory, when it is one this can use."""
    if not cwd or not cwd.startswith("/"):
        return None
    return PurePosixPath(posixpath.normpath(cwd))


def _moved(directory: PurePosixPath | None,
           operands: tuple[Word, ...]) -> PurePosixPath | None:
    """Where a ``cd`` leaves the working directory.

    Anything but exactly one literal operand leaves it unknown: no
    argument is ``$HOME``, ``-`` is the previous directory, and a word
    the shell would expand is not a path this can follow. An absolute
    target is knowable again even from an unknown directory.
    """
    if len(operands) != 1 or not operands[0].literal:
        return None
    target = operands[0].text
    if target.startswith("-"):
        return None
    if target.startswith("/"):
        return PurePosixPath(posixpath.normpath(target))
    if directory is None:
        return None
    return PurePosixPath(posixpath.normpath(f"{directory}/{target}"))


def _pin_holding(directory: PurePosixPath | None,
                 pins: tuple[Path, ...]) -> Path | None:
    """The pin this directory sits in, if it sits in one.

    A directory that could not be established sits in none of them,
    which is what makes doubt a refusal.
    """
    if directory is None:
        return None
    for pin in pins:
        if _holds(_posix(pin), directory):
            return pin
    return None


def _holds(here: PurePosixPath, directory: PurePosixPath) -> bool:
    """Whether ``directory`` is ``here`` or below it."""
    return directory == here or here in directory.parents


def _posix(path: Path) -> PurePosixPath:
    """A declared pin as this module compares directories."""
    return PurePosixPath(path.as_posix())


def _named(directory: PurePosixPath | None, root: Path) -> str | None:
    """A directory as the repository names it, for the reason line."""
    if directory is None:
        return None
    top = PurePosixPath(root.as_posix())
    if directory == top:
        return "the repository root"
    if top in directory.parents:
        return directory.relative_to(top).as_posix() + "/"
    return directory.as_posix()


def _is_prefix(word: Word) -> bool:
    """Whether this word is one of the shell's own, or a wrapper's, in
    front of a command rather than being one."""
    return word.text in PREFIX_WORDS or _is_assignment(word)


def _is_assignment(word: Word) -> bool:
    """Whether a word is a ``NAME=value`` prefix rather than a command."""
    name, separator, _ = word.text.partition("=")
    if not separator or not name:
        return False
    return all(character in _ASSIGNMENT_CHARACTERS for character in name)


def _without_heredoc_bodies(command: str) -> str:
    """The command with everything a heredoc feeds a program removed.

    A body is text, and a line of it that happens to start with
    ``flutter`` runs nothing. Leaving it in would make the guard reject
    what a command writes, which is the false positive that gets a guard
    disabled.
    """
    lines = command.splitlines()
    kept: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        kept.append(line)
        index += 1
        delimiter = _heredoc_delimiter(line)
        if delimiter is None:
            continue
        while index < len(lines) and lines[index].strip() != delimiter:
            index += 1
        index += 1
    return "\n".join(kept)


def _heredoc_delimiter(line: str) -> str | None:
    """The word a heredoc opened on this line ends at, if it opened one."""
    marker = line.find("<<")
    if marker < 0:
        return None
    rest = line[marker + 2:].lstrip("-").strip()
    if not rest or rest.startswith("<"):
        return None
    word = rest.split()[0]
    return word.strip("'\"")


def _cut(command: str) -> list[Segment]:
    """Scan the command once, emitting a segment per operator."""
    found: list[Segment] = []
    words: list[Word] = []
    start = 0
    index = 0
    while index < len(command):
        character = command[index]
        if character in " \t\r":
            index += 1
            continue
        operator = _operator_at(command, index)
        if operator is not None:
            found.append(_segment(words, command[start:index], start))
            words = []
            index += len(operator)
            start = index
            continue
        if character in "()":
            words.append(Word(text=character, literal=True, start=index,
                              end=index + 1))
            index += 1
            continue
        word, index = _word_at(command, index)
        words.append(word)
    found.append(_segment(words, command[start:], start))
    return [segment for segment in found if segment.words]


def _operator_at(command: str, index: int) -> str | None:
    """The operator starting here, longest first, or None."""
    for operator in _OPERATORS:
        if command.startswith(operator, index):
            return operator
    return None


def _word_at(command: str, index: int) -> tuple[Word, int]:
    """Read one word, and say where it ended.

    Quoting is removed from the text, because ``cd "frontend"`` names
    the same directory as ``cd frontend``. What is *not* removed is the
    record that the shell would have expanded something: a word holding
    a substitution or a variable stays non-literal however it is quoted,
    since its text is not the path it will become.
    """
    text: list[str] = []
    literal = True
    start = index
    while index < len(command):
        character = command[index]
        if character in " \t\r()" or _operator_at(command, index):
            break
        if character == "\\":
            if index + 1 < len(command):
                text.append(command[index + 1])
                index += 2
                continue
            index += 1
            continue
        if character == "'":
            quoted, index = _until(command, index + 1, "'")
            text.append(quoted)
            continue
        if character == '"':
            quoted, raw, index = _double_quoted(command, index + 1)
            text.append(quoted)
            literal = literal and not _expands(raw)
            continue
        if character == "$" and command.startswith("$(", index):
            substitution, index = _balanced(command, index + 2)
            text.append(f"$({substitution})")
            literal = False
            continue
        if character == "`":
            quoted, index = _until(command, index + 1, "`")
            text.append(f"`{quoted}`")
            literal = False
            continue
        text.append(character)
        literal = literal and not _expands(character)
        index += 1
    return Word(text="".join(text), literal=literal, start=start,
                end=index), index


def _until(command: str, index: int, closing: str) -> tuple[str, int]:
    """Everything up to the closing quote; an unclosed one runs to the end."""
    end = command.find(closing, index)
    if end < 0:
        return command[index:], len(command)
    return command[index:end], end + 1


def _double_quoted(command: str, index: int) -> tuple[str, str, int]:
    """A double-quoted string's text, what was written, and where the
    string ended.

    Inside double quotes a backslash escapes only ``"``, ``\\``, ``$``,
    a backtick and a newline (POSIX); before anything else it is itself.
    So ``"a\\"b"`` is ``a"b``, one string, not ``a\\`` and an open
    quote. An escaped newline is a continuation and leaves nothing.
    What was written is returned too: an escaped ``$`` is still a ``$``
    to whoever asks whether the shell would change the word.
    """
    text: list[str] = []
    start = index
    while index < len(command) and command[index] != '"':
        character = command[index]
        escaped = command[index + 1:index + 2]
        if character == "\\" and escaped in ('"', "\\", "$", "`", "\n"):
            text.append("" if escaped == "\n" else escaped)
            index += 2
            continue
        text.append(character)
        index += 1
    end = index + 1 if index < len(command) else index
    return "".join(text), command[start:index], end


def _balanced(command: str, index: int) -> tuple[str, int]:
    """Everything up to the ``)`` that closes a ``$(``, nesting counted."""
    depth = 1
    start = index
    while index < len(command):
        if command[index] == "(":
            depth += 1
        elif command[index] == ")":
            depth -= 1
            if depth == 0:
                return command[start:index], index + 1
        index += 1
    return command[start:], len(command)


def _expands(text: str) -> bool:
    """Whether the shell would turn this text into something else."""
    return any(character in text for character in _EXPANSIONS)


def _segment(words: list[Word], source: str, offset: int) -> Segment:
    """One segment, with its words placed in its own trimmed source.

    The words carry offsets into the whole command line; a segment is
    quoted back on its own, so they are rebased onto what it kept.
    """
    lead = len(source) - len(source.lstrip())
    base = offset + lead
    placed = tuple(replace(word, start=word.start - base,
                           end=word.end - base)
                   for word in words)
    return Segment(words=placed, source=source.strip())
