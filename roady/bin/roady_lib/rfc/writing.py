"""Commit one RFC's directory in the store, and read back what it took.

``rfc new`` and ``rfc state`` both end here. The commit is limited to
the RFC's directory by pathspec, as every roady writer's is: the store
is one repository every worktree writes, and what another agent has
staged stays staged.

What the commit carried and what it left are read back from git after
the write, never predicted (``task/carried.py`` says why), and in the
same shape the task writers print: ``task/cli.py``'s
``report_committed`` prints both. What commits a file left behind is a
move to the state the RFC already has, which the flow always allows.
"""

from __future__ import annotations

from pathlib import Path

from ..configuration import Identity
from ..repository import (
    commit_paths,
    committed_deletions,
    committed_files,
    uncommitted_files,
)
from ..task.carried import Account, Left, carried_names


def commit_rfc(store: Path, directory: str, message: str,
               identity: Identity) -> str | None:
    """Commit what is in one RFC's directory, and nothing else.

    Args:
        store: the store, a directory inside its working tree.
        directory: the RFC's directory, relative to the store.
        message: subject and body.
        identity: who the store's commits are made by.

    Returns:
        The commit's hash, or None when the directory had nothing to
        commit.

    Raises:
        RoadyError: git is missing or refused the commit.
    """
    return commit_paths(store, message, identity.name, identity.email,
                        (directory,))


def account(store: Path, directory: str, written: str | None,
            rfc_id: str, state: str) -> Account:
    """What the commit carried of the directory, and what it left.

    Args:
        store: the store.
        directory: the RFC's directory, relative to the store.
        written: the commit, or None when there was none.
        rfc_id: the RFC, for the command that commits a left file.
        state: its state now.
    """
    paths = (directory,)
    carried: tuple[str, ...] = ()
    if written is not None:
        carried = carried_names(
            paths, committed_files(store, written, paths),
            committed_deletions(store, written, paths))
    committer = state_command(rfc_id, state)
    left = tuple(Left(file, committer, (file,))
                 for file in uncommitted_files(store, paths))
    return Account(carried, left)


def state_command(rfc_id: str, state: str) -> str:
    """The command that commits an edit left in an RFC's directory."""
    return f"roady rfc state {rfc_id} {state}"
