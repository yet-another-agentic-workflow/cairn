"""Matching a ``binds`` glob against a path, segment by segment.

Two questions, two functions. ``matches`` asks whether a glob covers one
exact file, which is what ``check`` needs when it asks whether a glob
matches anything the working tree holds. ``overlaps`` asks whether a glob
and a query path *could* share a file, which is what ``for`` needs: the
query is routinely a directory, or a file that does not exist yet
because the agent is about to write it.

Neither ``fnmatch`` nor ``PurePath.match`` answers either question.
``fnmatch`` lets ``*`` cross a ``/``, so
``frontend/lib/*/domain/*_record_handler.dart`` would match three
directories deep; ``PurePath.match`` anchors from the right, so
``backend/**`` would match a path that merely ends that way. So the glob
is translated here, one segment at a time:

    *   any run of characters inside one segment
    ?   one character inside one segment
    **  a whole segment, standing for any number of them

``overlaps`` over-returns on purpose. ``for frontend/lib`` names every
record binding anything below it, and a ``**`` anywhere in the glob
short-circuits to true. That is the safe direction under P001: a filter
returning too much costs a read, one returning too little is a silent
wrong answer.
"""

from __future__ import annotations

import re
from functools import lru_cache

# The segment that stands for any number of segments.
ANY_DEPTH = "**"


def matches(glob: str, path: str) -> bool:
    """Does this glob cover this exact file?

    Args:
        glob: a ``binds`` entry, repo-relative and POSIX-separated.
        path: one file path, repo-relative.

    Returns:
        Whether the glob names that file. A glob binding a directory
        (``frontend/lib/notes/**``) covers the files below it and not
        the directory itself, which is never one of the paths it is
        matched against.
    """
    return _pattern(glob).match(_normalised(path)) is not None


def overlaps(glob: str, query: str) -> bool:
    """Could this glob and this query path share a file?

    Args:
        glob: a ``binds`` entry, repo-relative and POSIX-separated.
        query: a file or a directory, repo-relative. It does not have to
            exist.

    Returns:
        Whether some file exists that both would name. A query naming a
        directory above what the glob binds overlaps it, and so does one
        naming a file below it.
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
def _pattern(glob: str) -> re.Pattern:
    """The whole glob as one anchored expression.

    Cached because ``check`` runs every glob against every file the
    working tree holds, which is 82 globs over a few hundred paths.
    """
    return re.compile(f"{_expression(_segments(glob))}$")


def _expression(segments: tuple[str, ...]) -> str:
    parts = []
    for index, segment in enumerate(segments):
        last = index == len(segments) - 1
        if segment == ANY_DEPTH:
            # Last, it swallows the remainder; in the middle it stands
            # for any number of segments, including none, so that
            # ``a/**/b`` names ``a/b`` as well as ``a/x/y/b``.
            parts.append(".*" if last else "(?:[^/]+/)*")
            continue
        parts.append(_segment_expression(segment))
        if not last:
            parts.append("/")
    return "".join(parts)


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
