"""What the worked repository holds, asked of git.

Where that repository *is* is ``configuration.py``'s question; this
module takes the answer as an argument and asks git the rest.

Two questions.

**Which files are in this working tree?** The same one for all three
groups that ask it. Git already knows, and its answer leaves out what
is ignored — a slice registry checked against a build directory would
report findings nobody can fix. A file written this session is in it,
because a task that adds a trap, a ``binds`` entry or a slice port is a
task writing a record about code it has just created.

**Which working trees share this repository?** A project is worked by
several checkouts at once, some nested inside the main one under
``.claude/worktrees/``. Two things need the list: a relative path that
leaves the checkout is read from the main worktree, so every worktree
finds the one store beside it; and the guard lets the toolchain run in
a pin of any of them. Both ask it only when the answer could change
something, because it costs a process.

roady carries a module of this name too, and a much larger one: it moves
paths, reads branches, stages and amends. None of that is a question
about a decision, a slice or a path, so none of it is here. The two are
not shared, because the tools ship separately and a shared library is a
third thing to version; the worktree listing is parsed here for the two
lines cairn reads.

``_git_output`` fails when git fails. An exit code is never an answer
here.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .errors import CairnError

# What ``git worktree list --porcelain`` calls the two lines read here.
# A record opens with ``worktree <path>``; ``bare`` is a word alone.
_WORKTREE_LINE = "worktree "
_BARE_LINE = "bare"


@dataclass(frozen=True)
class Worktrees:
    """Every working tree of one repository, as git lists them.

    Args:
        checkouts: each listed directory that is a checkout, the main
            one first when it is one. A bare main is not a checkout and
            is left out.
        main: the main worktree, or None when the repository is bare
            and has none. git lists it first from every worktree of
            one repository, which is what makes it an anchor they can
            all agree on.
    """

    checkouts: tuple[Path, ...]
    main: Path | None

    def holding(self, directory: Path) -> Path | None:
        """The checkout ``directory`` is in, or None when it is in none.

        The deepest one: a worktree nested in the main checkout is
        inside both, and it is the nested one whose files those are.
        """
        found = [checkout for checkout in self.checkouts
                 if inside(directory, checkout)]
        return max(found, key=lambda path: len(path.parts), default=None)

    def counterpart(self, directory: Path, checkout: Path) -> Path | None:
        """``directory``'s place in ``checkout``.

        The same position relative to ``checkout`` as ``directory`` has
        in the checkout holding it, so a configuration below the top of
        one worktree maps to the same place below the top of another.

        Returns:
            None when no listed checkout holds ``directory``.
        """
        holding = self.holding(directory)
        if holding is None:
            return None
        return checkout / _normal(directory).relative_to(holding)


def worktrees(root: Path) -> Worktrees:
    """The working trees sharing the repository ``root`` is in.

    Args:
        root: a directory inside any of them.

    Raises:
        CairnError: git is not installed, or ``root`` is in no working
            tree.
    """
    records = _worktree_records(
        _git_output(root, "worktree", "list", "--porcelain"))
    checkouts = tuple(Path(path) for path, bare in records if not bare)
    first_path, first_bare = records[0]
    return Worktrees(checkouts=checkouts,
                     main=None if first_bare else Path(first_path))


def _worktree_records(listing: str) -> tuple[tuple[str, bool], ...]:
    """Each record's directory, and whether it is the bare one.

    Records are separated by a blank line; every other line of one is a
    key and an optional value, and only two of them matter here.
    """
    records: list[tuple[str, bool]] = []
    for block in listing.split("\n\n"):
        lines = block.splitlines()
        paths = [line[len(_WORKTREE_LINE):] for line in lines
                 if line.startswith(_WORKTREE_LINE)]
        if paths:
            records.append((paths[0], _BARE_LINE in lines))
    if not records:
        raise CairnError("git listed no working tree")
    return tuple(records)


def inside(path: Path, directory: Path) -> bool:
    """Whether ``path``, its ``..`` collapsed, is ``directory`` or in it.

    Lexical, because the question is asked of paths that need not exist
    yet — a store nobody has created still has an answer — and
    resolving a symlink would ask the disk.
    """
    return _normal(path).is_relative_to(directory)


def _normal(path: Path) -> Path:
    """``path`` with its ``..`` and ``.`` collapsed, without the disk."""
    return Path(os.path.normpath(path))


def present_files(root: Path) -> tuple[Path, ...]:
    """Every file the working tree holds under ``root``, relative to it.

    Tracked or not, as long as git does not ignore it. A path the index
    still holds but the tree has lost is not one of them, which is why
    the deleted list is subtracted rather than trusted away.

    Args:
        root: a git working tree; the repository being worked on.

    Returns:
        The present paths, sorted, relative to ``root``.

    Raises:
        CairnError: git is not installed, or ``root`` is not a working
            tree.
    """
    listing = _git_output(root, "ls-files", "-z", "--cached", "--others",
                          "--exclude-standard")
    gone = frozenset(_names(_git_output(root, "ls-files", "-z",
                                        "--deleted")))
    # Sorted and de-duplicated because git answers neither: the union
    # comes back others-then-cached rather than in one order, and
    # ``--cached`` prints a line per stage while a merge is conflicted.
    # ``load_traps`` promises traps in file order, and a findings list
    # that reshuffles with the index is one nobody can diff.
    return tuple(Path(name) for name in
                 sorted(set(_names(listing)) - gone))


def _names(listing: str) -> tuple[str, ...]:
    """The paths in one NUL-separated ``ls-files`` answer."""
    return tuple(name for name in listing.split("\0") if name)


def _git_output(root: Path, *arguments: str) -> str:
    """Run one git command that has to succeed, and return its stdout."""
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), *arguments],
            capture_output=True, text=True, check=False,
        )
    except FileNotFoundError as error:
        raise CairnError(
            "git is required to read what this repository holds; "
            "install it and try again"
        ) from error
    if completed.returncode != 0:
        raise CairnError(
            f"git {' '.join(arguments)} failed in {root}: "
            f"{completed.stderr.strip()}"
        )
    return completed.stdout
