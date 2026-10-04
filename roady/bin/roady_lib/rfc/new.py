"""Creating an RFC: the id it gets, the two files, and the one write.

An RFC arrives in the shape the schema's ``rfc:`` section declares: every
header key, in the order the schema lists them, and the body's headings.
Three values the command knows — the id, the title and ``draft`` — and
every other key arrives empty, ``[]`` where it holds a list: the
question, the options and the reviewers are the lead's judgement, and a
default would read as one.

Everything here but ``create`` is a function of the sweep and the
schema it is handed, as in ``task/new.py``, so the rendering is tested
with no git repository.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ..task.ids import Sweep
from ..task.new import EMPTY_LIST, NewFile
from .errors import RfcError
from .ids import next_free
from .schema import BODY_FILE, META_FILE, RfcSchema

# The state every RFC is created in.
NEW_STATE = "draft"


@dataclass(frozen=True)
class Allocation:
    """The RFC that would be created, decided before anything is written.

    ``directory`` is relative to the store.
    """

    rfc_id: str
    name: str
    directory: str
    files: tuple[NewFile, ...]
    sweep: Sweep


def allocate(swept: Sweep, schema: RfcSchema, slug: str,
             title: str) -> Allocation:
    """Decide the id and render both files. Nothing is written.

    Args:
        swept: what every branch and working tree claims under the RFC
            directory.
        schema: the ``rfc:`` section, which declares the shape.
        slug: the rest of the directory name, already checked.
        title: the question, in the words of whom it matters to.
    """
    rfc_id = next_free(swept.claims, schema.id_prefix)
    name = f"{rfc_id}-{slug}"
    directory = PurePosixPath(schema.directory, name).as_posix()
    empty = len(schema.header.fields) - len(_known(rfc_id, title))
    files = (
        NewFile(f"{directory}/{META_FILE}",
                render_meta(schema, rfc_id, title),
                f"{empty} fields empty"),
        NewFile(f"{directory}/{BODY_FILE}",
                render_body(title, schema.body_sections),
                f"{len(schema.body_sections)} sections"),
    )
    return Allocation(rfc_id, name, directory, files, swept)


def render_meta(schema: RfcSchema, rfc_id: str, title: str) -> str:
    """``00-meta.yml``: every key the schema declares, in its order."""
    known = _known(rfc_id, title)
    lines = []
    for field in schema.header.fields:
        value = known.get(field.name,
                          EMPTY_LIST if field.is_list else "")
        lines.append(f"{field.name}: {value}".rstrip())
    return "\n".join(lines) + "\n"


def render_body(title: str, sections: tuple[str, ...]) -> str:
    """``10-body.md``: the title, then the schema's headings, empty."""
    headings = [f"# {title}", *(f"# {section}" for section in sections)]
    return "\n\n".join(headings) + "\n"


def create(store: Path, allocation: Allocation) -> tuple[Path, ...]:
    """Write the RFC's directory and its two files. Stages nothing.

    Raises:
        RfcError: the directory is already there.
        OSError: a file could not be written.
    """
    directory = store / allocation.directory
    if directory.exists():
        raise RfcError(
            f"{directory} is already there; two RFCs in one directory "
            f"is the collision the id sweep exists to prevent")
    directory.mkdir(parents=True)
    written = []
    for file in allocation.files:
        path = store / file.path
        path.write_text(file.content, encoding="utf-8")
        written.append(path)
    return tuple(written)


def _known(rfc_id: str, title: str) -> dict[str, str]:
    """The keys the command can answer for. There are three."""
    return {"id": rfc_id, "title": _quoted(title), "state": NEW_STATE}


def _quoted(text: str) -> str:
    """A YAML double-quoted scalar, as a task's title is written."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
