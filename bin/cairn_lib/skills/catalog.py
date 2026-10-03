"""The skills this tool ships: what they are called, and where they are.

A skill is one markdown file per activity — frontmatter naming it and
saying when to reach for it, prose saying how. They ship inside the tool
rather than inside a project because they are versioned with the
commands they call: a skill naming a command this version does not have
is the drift this arrangement prevents.

They are therefore found relative to this package and not through the
configuration. A project consumes a skill by name, never by path, which
is what lets several checkouts of several projects share one
installation.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from ..documents import MalformedDocument, parse
from ..errors import CairnError

# The line that opens and closes YAML frontmatter, as everywhere else
# here.
FRONTMATTER_FENCE = "---"

# What a skill is called once it is installed somewhere that reads
# directories rather than files. The link renames; the source stays one
# flat file per skill.
INSTALLED_NAME = "SKILL.md"

__all__ = ["Skill", "SkillError", "directory", "catalogue", "find",
           "install"]


class SkillError(CairnError):
    """A skill could not be read or installed. The message is for the
    user."""


@dataclass(frozen=True)
class Skill:
    """One shipped procedure: its name, when to reach for it, its file."""

    name: str
    description: str
    path: Path


def directory() -> Path:
    """Where this installation keeps its skills."""
    return Path(__file__).resolve().parents[3] / "skills"


def catalogue() -> list[Skill]:
    """Every skill that ships, in name order.

    Returns:
        One :class:`Skill` per markdown file in the skills directory.

    Raises:
        SkillError: the directory is missing, or a file in it has no
            usable frontmatter.
    """
    root = directory()
    if not root.is_dir():
        raise SkillError(
            f"this installation ships no skills: {root} is not a "
            f"directory"
        )
    return [_read(path) for path in sorted(root.glob("*.md"))]


def find(name: str) -> Skill:
    """The skill called ``name``.

    Args:
        name: the skill's name, which is also its file's stem.

    Raises:
        SkillError: no skill goes by that name; the message lists the
            ones that do, because a near miss is the common case. It
            also names roady's command for the same name: the plugin
            ships both tools' skills under one prefix, so a work-record
            skill is typed ``/cairn:task-prepare`` and then asked of the
            wrong tool. Whether roady has it is roady's to say — cairn
            neither lists nor mirrors another tool's skills.
    """
    for skill in catalogue():
        if skill.name == name:
            return skill
    known = ", ".join(skill.name for skill in catalogue())
    raise SkillError(
        f"no skill named '{name}'; this one ships {known}. The "
        f"work-record skills ship with roady: roady skills path {name}"
    )


def install(into: Path) -> list[Skill]:
    """Link every shipped skill into ``into``, one directory each.

    The link is what keeps an installed skill current: editing the file
    here changes what every project that linked it reads, with nothing
    to re-run. Only adding or removing a skill needs this command again.

    Args:
        into: the directory to link into. Created if it is not there.

    Returns:
        The skills linked, in the order they were written.

    Raises:
        SkillError: a name in ``into`` is taken by something that is not
            one of these links, which is refused rather than replaced.
    """
    skills = catalogue()
    into.mkdir(parents=True, exist_ok=True)
    for skill in skills:
        _link(skill, into / skill.name / INSTALLED_NAME)
    return skills


def _link(skill: Skill, link: Path) -> None:
    """One skill, linked at ``link``, replacing an older link of ours."""
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        raise SkillError(
            f"{link} is a file, not a link this command wrote; remove "
            f"it if the skill should be linked instead"
        )
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(_relative(skill.path, link.parent))


def _relative(target: Path, start: Path) -> Path:
    """``target`` as ``start`` reaches it, relative where that means
    something.

    A relative link survives both directories moving together, which is
    the case when the installation and the projects share a parent. It
    stays absolute where the only shared ancestor is the root: the
    relative form would then be a chain of ``..`` that is longer, no more
    durable, and unreadable in a directory listing.
    """
    try:
        shared = Path(os.path.commonpath([target, start]))
    except ValueError:      # different drives; POSIX never raises
        return target
    if shared == Path(shared.root):
        return target
    return Path(os.path.relpath(target, start))


def _read(path: Path) -> Skill:
    """One skill file, as its frontmatter declares it.

    The name is checked against the file it is in rather than taken from
    it: the two are what a reader matches, and a file whose frontmatter
    disagrees would install under one name and be referred to by the
    other.
    """
    frontmatter = _frontmatter(path)
    name = _text(frontmatter.get("name"))
    description = _text(frontmatter.get("description"))
    if not name or not description:
        raise SkillError(
            f"{path} declares no name or no description; both are what "
            f"'skills list' reads and what an agent matches on"
        )
    if name != path.stem:
        raise SkillError(
            f"{path} declares the name '{name}'; a skill is referred to "
            f"by its file, so the two have to agree"
        )
    return Skill(name=name, description=description, path=path)


def _frontmatter(path: Path) -> dict:
    """The YAML above the prose, as a mapping."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != FRONTMATTER_FENCE:
        raise SkillError(f"{path} opens with no frontmatter fence")
    for index in range(1, len(lines)):
        if lines[index].strip() == FRONTMATTER_FENCE:
            return _parsed(path, "".join(lines[1:index]))
    raise SkillError(f"{path} never closes its frontmatter fence")


def _parsed(path: Path, text: str) -> dict:
    try:
        document = parse(text)
    except MalformedDocument as error:
        raise SkillError(f"{path}: {error}") from error
    if not isinstance(document, dict):
        raise SkillError(f"{path} has frontmatter that is not a mapping")
    return document


def _text(value) -> str:
    """One declared string, collapsed; anything else reads as absent."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())
