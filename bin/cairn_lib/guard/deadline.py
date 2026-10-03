"""A wall-clock bound on one step of the guard.

The guard runs before every Bash call, so a step that can take
unbounded time stalls the session. The one such step is a regular
expression search: a pattern like ``(x+x+)+y`` backtracks exponentially
in the length of the text, and the text is the agent's own command.

The bound is ``SIGALRM`` from a one-shot ``setitimer``. CPython's
matcher checks for signals while it backtracks, so the handler's
exception interrupts a search in progress; a thread could not, since
``re`` holds the interpreter until it returns. Whatever handler and
timer were set before are put back afterwards.

It refuses to bound anything off the main thread, or where the platform
has no ``SIGALRM``: there the step runs unbounded, which is how the
guard ran before. The hook process is single-threaded on Linux and
macOS, which is where it runs.
"""

from __future__ import annotations

import signal
import time
from contextlib import contextmanager
from typing import Iterator


class Expired(Exception):
    """The step ran past its bound. Never escapes the guard group."""


@contextmanager
def bounded(seconds: float) -> Iterator[None]:
    """Run the body for at most ``seconds``, or raise :class:`Expired`.

    Args:
        seconds: the bound, in wall-clock seconds; more than zero.
    """
    try:
        previous = signal.signal(signal.SIGALRM, _expire)
    except (AttributeError, ValueError):
        yield
        return
    began = time.monotonic()
    earlier, interval = signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        try:
            signal.setitimer(signal.ITIMER_REAL, 0)
        finally:
            _restore(previous, earlier, interval,
                     time.monotonic() - began)


def _expire(signum, frame) -> None:
    raise Expired()


def _restore(previous, earlier: float, interval: float,
             elapsed: float) -> None:
    """Put back the handler, and the timer less the time spent here.

    A handler installed from outside Python reads back as None, which
    ``signal.signal`` will not take; the default stands in for it.
    """
    signal.signal(signal.SIGALRM,
                  signal.SIG_DFL if previous is None else previous)
    if earlier > 0:
        signal.setitimer(signal.ITIMER_REAL,
                         max(earlier - elapsed, 1e-6), interval)
