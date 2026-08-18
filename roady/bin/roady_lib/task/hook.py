"""Turn on the pre-commit hook this repository ships.

The hook script itself is tracked, so it is reviewed and versioned like
any other file. Turning it on is per clone, because ``core.hooksPath``
is git config rather than repository content — and worktrees sharing one
``.git`` are turned on together, which is what the maintainer's three
want.

git is run here rather than through ``repository``: ``config --get``
exits 1 when the key is unset, which is an answer rather than a failure.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .errors import TaskError

HOOKS_DIRECTORY = ".githooks"
HOOKS_PATH_KEY = "core.hooksPath"

# git's own exit code for "that key is not set here".
_KEY_NOT_SET = 1


def install_hook(root: Path) -> str:
    """Point ``root``'s git at the hooks directory this repository ships.

    Args:
        root: the working tree to configure. Always passed explicitly,
            so that a test against a temporary repository cannot reach
            the real one.

    Returns:
        One line saying what changed, for the user.

    Raises:
        TaskError: another hooks directory is configured, or git failed.
    """
    configured = _configured_hooks_path(root)
    if configured == HOOKS_DIRECTORY:
        return f"{HOOKS_PATH_KEY} already points at {HOOKS_DIRECTORY}/"
    if configured:
        raise TaskError(
            f"{HOOKS_PATH_KEY} points at {configured}, not "
            f"{HOOKS_DIRECTORY}/. Another guard is installed here; "
            f"replace it by hand if that is what you mean to do."
        )
    _run_git(root, "config", "--local", HOOKS_PATH_KEY, HOOKS_DIRECTORY)
    return (f"{HOOKS_PATH_KEY} set to {HOOKS_DIRECTORY}/; "
            f"'bin/roady task check' now runs before every commit here")


def _configured_hooks_path(root: Path) -> str:
    """What this working tree is set to, or "" when it is set to nothing.

    ``--local`` because the setting is per repository: a hooks path set
    globally belongs to every other repository too, and installing here
    overrides it here without disturbing it there.
    """
    completed = _run_git(root, "config", "--local", "--get",
                         HOOKS_PATH_KEY, missing_is_answer=True)
    return completed.stdout.strip()


def _run_git(root: Path, *arguments: str,
             missing_is_answer: bool = False) -> subprocess.CompletedProcess:
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), *arguments],
            capture_output=True, text=True, check=False,
        )
    except FileNotFoundError as error:
        raise TaskError(
            "git is required to install the hook; install it and try "
            "again"
        ) from error
    if completed.returncode == _KEY_NOT_SET and missing_is_answer:
        return completed
    if completed.returncode != 0:
        raise TaskError(
            f"git {' '.join(arguments)} failed in {root}: "
            f"{completed.stderr.strip()}"
        )
    return completed
