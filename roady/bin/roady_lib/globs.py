"""Whether a glob and a path could share a file, segment by segment.

``touching`` asks one question of a path: could a task's ``paths``
entry and this query name the same file? The query is routinely a
directory, or a file that does not exist yet because the agent is about
to write it, so the answer has to be "could they" rather than "does it".

Neither ``fnmatch`` nor ``PurePath.match`` answers it. ``fnmatch`` lets
``*`` cross a ``/``, so ``frontend/lib/*/domain/*_handler.dart`` would
match three directories deep; ``PurePath.match`` anchors from the right,
so ``backend/**`` would match a path that merely ends that way. So the
glob is walked here, one segment at a time:

    *   any run of characters inside one segment
    ?   one character inside one segment
    **  a whole segment, standing for any number of them

It over-returns on purpose. A query naming a directory above what the
glob covers overlaps it, and a ``**`` anywhere short-circuits to true.
That is the safe direction: a filter returning too much costs a read,
one returning too little is a silent wrong answer.

cairn has a module of the same shape, because it asks the same question
of a decision's ``binds``. The two are not shared: the tools ship
separately, and this copy carries only the half roady uses — cairn's
also answers "does this glob cover this exact file", which nothing here
asks.
"""

from __future__ import annotations

import re
from functools import lru_cache

# The segment that stands for any number of segments.
ANY_DEPTH = "**"


def overlaps(glob: str, query: str) -> bool:
    """Could this glob and this query path share a file?

    Args:
        glob: a ``paths`` entry, repo-relative and POSIX-separated.
        query: a file or a directory, repo-relative. It does not have to
            exist.

    Returns:
        Whether some file exists that both would name. A query naming a
        directory above what the glob covers overlaps it, and so does
        one naming a file below it.
    """
    return _overlaps(_segments(glob), _segments(query))


def _overlaps(glob: tuple[str, ...], query: tuple[str, ...]) -> bool:
    """The recursive walk, one segment off each side at a time."""
    if not glob:
        # The glob is spent. Anything left of the query sits below a
        # file the glob named, so nothing can be shared.
        return not query
    if glob[0] == ANY_DEPTH:
        return True
    if not query:
        # The query is a directory above what the glob still describes.
        return True
    if not _segment_matches(glob[0], query[0]):
        return False
    return _overlaps(glob[1:], query[1:])


def _segment_matches(segment: str, name: str) -> bool:
    """Does one glob segment name one path segment?"""
    return _segment_pattern(segment).match(name) is not None


def _segments(path: str) -> tuple[str, ...]:
    """A path as its meaningful segments.

    Empty segments and ``.`` are dropped, so a trailing slash and a
    ``./`` prefix are the same query as the path without them.
    """
    return tuple(part for part in _normalised(path).split("/")
                 if part and part != ".")


def _normalised(path: str) -> str:
    return path.strip().replace("\\", "/").strip("/")


@lru_cache(maxsize=None)
def _segment_pattern(segment: str) -> re.Pattern:
    return re.compile(f"{_segment_expression(segment)}$")


def _segment_expression(segment: str) -> str:
    """One segment, where neither wildcard may cross a separator."""
    written = []
    for character in segment:
        if character == "*":
            written.append("[^/]*")
        elif character == "?":
            written.append("[^/]")
        else:
            written.append(re.escape(character))
    return "".join(written)
