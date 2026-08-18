"""Creating a task: the id it gets, the two files, and the one write.

A new task arrives in the shape ``schema.yml`` declares — the metadata
field order, the five headings of a description — read out of the schema
rather than copied into this module. Four values the command knows: the
id, the title, ``backlog``, and today's date. Fourteen it does not, and
those arrive **empty**, because a default score is indistinguishable
from a judged one and an invented abstract is worse than none.

The one list this module carries of its own is which optional fields a
new task starts with. Everything else is a read.

Everything here but ``create`` is a function of the sweep and the schema
it is handed, so the rendering is tested with no git repository and no
roadmap on disk — the split ``accept.py`` established.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ..roadmap.schema import (
    DESCRIPTION_FILE,
    META_FILE,
    MetaFields,
    description_sections,
    meta_fields,
)
from .errors import TaskError
from .ids import Sweep, next_free
from .paths import repository_relative
from .tiers import TASKS_DIRECTORY, tier_for_status

# The status every task is created in, and the tier that implies.
NEW_STATUS = "backlog"

# The optional fields a new task starts with. `created` because the
# command knows the date; the two `ai_confidence` fields because
# task-create requires them of every new task. Not `legacy_id`, which
# schema.yml says is never assigned to a task created here, and not
# `tags`, `updated` or `owner`, which a task acquires later if at all.
SKELETON_OPTIONAL = ("created", "ai_confidence", "ai_confidence_reason")

# What a field with nothing in it is written as. `[]` where the declared
# type is a list, so that reading the file back gives an empty list
# rather than None and no consumer has to tolerate both.
EMPTY_LIST = "[]"


@dataclass(frozen=True)
class NewFile:
    """One file to write, its path relative to the roadmap root.

    ``summary`` says what is left to fill in, because that is the whole
    of what the reader has to do next.
    """

    path: str
    content: str
    summary: str


@dataclass(frozen=True)
class Allocation:
    """The task that would be created, decided before anything is written.

    ``sweep`` rides along so that whoever prints this can say what the
    id was chosen against. A number nobody sees is not evidence.
    """

    task_id: str
    prefix: str
    name: str
    directory: str
    files: tuple[NewFile, ...]
    sweep: Sweep


def allocate(swept: Sweep, schema: dict, prefix: str, slug: str,
             title: str, created: str) -> Allocation:
    """Decide the id and render both files. Nothing is written.

    Args:
        swept: what every branch and working tree claims.
        schema: the loaded ``schema.yml``, which declares the shape.
        prefix: the kind letter, already checked against the schema.
        slug: the rest of the directory name, already checked.
        title: what the task does, in the imperative.
        created: today, as ``YYYY-MM-DD``. Passed in rather than read,
            so that what this renders is a function of its arguments.

    Returns:
        The allocation, including both files' content.

    Raises:
        RoadmapError: the schema does not declare the shape to write.
    """
    fields = meta_fields(schema)
    sections = description_sections(schema)
    task_id = next_free(swept.claims, prefix)
    name = f"{task_id}-{slug}"
    tier = tier_for_status(NEW_STATUS)
    directory = PurePosixPath(TASKS_DIRECTORY, tier, name).as_posix()
    meta = NewFile(
        path=f"{directory}/{META_FILE}",
        content=render_meta(fields, task_id, title, created),
        summary=_empty_count(fields, task_id, title, created),
    )
    description = NewFile(
        path=f"{directory}/{DESCRIPTION_FILE}",
        content=render_description(title, sections),
        summary=f"{len(sections)} sections",
    )
    return Allocation(
        task_id=task_id,
        prefix=prefix,
        name=name,
        directory=directory,
        files=(meta, description),
        sweep=swept,
    )


def render_meta(fields: MetaFields, task_id: str, title: str,
                created: str) -> str:
    """Write ``00-meta.yml`` in the order the schema declares.

    Args:
        fields: the declared fields, in declaration order.
        task_id: the allocated id.
        title: the title, quoted here as every other task's is.
        created: today, as ``YYYY-MM-DD``.

    Returns:
        The file's content. Every field the command does not know is
        written empty, so the file is a list of questions in the order
        the schema asks them.
    """
    known = _known_values(task_id, title, created)
    lines = [f"{field}: {_value(field, known, fields)}".rstrip()
             for field in _skeleton_order(fields)]
    return "\n".join(lines) + "\n"


def render_description(title: str,
                       sections: tuple[str, ...]) -> str:
    """Write ``10-description.md``: the title, then the headings.

    Args:
        title: the task's title, as the document's own heading.
        sections: the headings the schema requires, in order.

    Returns:
        The file's content, with nothing under any heading. What goes
        there is the judgement the command is not making.
    """
    headings = [f"# {title}", *(f"# {section}" for section in sections)]
    return "\n\n".join(headings) + "\n"


def create(roadmap_root: Path, allocation: Allocation,
           root: Path) -> tuple[Path, ...]:
    """Write the task's directory and its files.

    The only thing here that touches disk. It stages nothing: two new
    files show up in ``git status`` on their own, and this tool stays out
    of the maintainer's index.

    Args:
        roadmap_root: the roadmap to create the task in.
        allocation: what :func:`allocate` decided.
        root: the repository a refusal names its path relative to.

    Returns:
        The files written, in the order they were written.

    Raises:
        TaskError: the directory is already there.
        OSError: a file could not be written.
    """
    directory = roadmap_root / allocation.directory
    if directory.exists():
        raise TaskError(
            f"{repository_relative(root, directory)} is already "
            f"there. Two tasks in one directory is the collision this "
            f"command exists to prevent, so it will not write into it."
        )
    directory.mkdir(parents=True)
    written = []
    for file in allocation.files:
        path = roadmap_root / file.path
        path.write_text(file.content, encoding="utf-8")
        written.append(path)
    return tuple(written)


def _skeleton_order(fields: MetaFields) -> tuple[str, ...]:
    """Every field a new task carries, in the order it is written."""
    return (*fields.required, *SKELETON_OPTIONAL)


def _known_values(task_id: str, title: str,
                  created: str) -> dict[str, str]:
    """The fields the command can answer for. There are four."""
    return {
        "id": task_id,
        "title": _quoted(title),
        "status": NEW_STATUS,
        "created": created,
    }


def _value(field: str, known: dict[str, str],
           fields: MetaFields) -> str:
    """One field's value: what is known, or nothing in its empty form."""
    if field in known:
        return known[field]
    return EMPTY_LIST if fields.is_list(field) else ""


def _empty_count(fields: MetaFields, task_id: str, title: str,
                 created: str) -> str:
    """How many fields the reader has to fill in.

    Derived from the same two things the file is: the skeleton, less what
    the command could answer. So the number cannot disagree with the file
    it describes.
    """
    known = _known_values(task_id, title, created)
    empty = len(_skeleton_order(fields)) - len(known)
    return f"{empty} fields empty"


def _quoted(text: str) -> str:
    """A YAML double-quoted scalar, as every task's title is written."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
