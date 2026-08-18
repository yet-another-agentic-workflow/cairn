"""Read a roadmap directory into the model. Nothing here writes."""

from __future__ import annotations

from pathlib import Path

try:
    import yaml
except ImportError as error:  # pragma: no cover - environment problem
    raise SystemExit(
        "PyYAML is required. Install it with:\n"
        "  pip install pyyaml        (or: apt install python3-yaml)"
    ) from error

from ..errors import RoadyError
from .model import LIFECYCLE_ORDER, Milestone, Roadmap, Task

TASK_META_FILE = "00-meta.yml"
TASK_DESCRIPTION_FILE = "10-description.md"
TASK_PLAN_FILE = "30-plan.md"
MILESTONE_META_FILE = "meta.yml"


class RoadmapError(RoadyError):
    """The roadmap could not be read. The message is for the user."""


def load_roadmap(root: Path) -> Roadmap:
    """Read every task and milestone below ``root``.

    Args:
        root: the roadmap directory, the one holding ``schema.yml``.

    Returns:
        A :class:`Roadmap` with milestones in plan order.

    Raises:
        RoadmapError: the directory is missing, holds no tasks, or one of
            its metadata files is unreadable.
    """
    if not root.is_dir():
        raise RoadmapError(f"No roadmap directory at {root}")

    warnings: list[str] = []
    tasks, duplicates = _load_tasks(root, warnings)
    if not tasks:
        raise RoadmapError(
            f"No tasks found below {root / 'tasks'}. Expected directories "
            f"like tasks/<id>-<slug>/{TASK_META_FILE}"
        )

    milestones = _load_milestones(root, warnings)
    return Roadmap(root, tasks, milestones, tuple(warnings),
                   tuple(duplicates))


def read_yaml_mapping(path: Path) -> dict:
    """Parse one YAML file of the roadmap's into a mapping.

    Args:
        path: a metadata file, or ``schema.yml``.

    Raises:
        RoadmapError: the file is missing, will not parse, or holds
            something other than a mapping.
    """
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise RoadmapError(f"Cannot read {path}: {error}") from error
    if not isinstance(content, dict):
        raise RoadmapError(f"{path} does not contain a YAML mapping")
    return content


def _load_tasks(root: Path,
                warnings: list[str]) -> tuple[dict[str, Task],
                                              list[Task]]:
    """Every task below ``root``, and the ones whose id was taken.

    A duplicate id is a defect, and dropping the second task hid it: it
    was on no board, so the only sign was a warning on stderr. The loser
    is kept beside the dict instead — ``Roadmap.tasks`` stays keyed by
    id, and everything that resolves a dependency or ranks the board
    still answers with the first.
    """
    tasks_root = root / "tasks"
    if not tasks_root.is_dir():
        raise RoadmapError(f"No tasks directory at {tasks_root}")

    tasks: dict[str, Task] = {}
    duplicates: list[Task] = []
    for meta_path in sorted(tasks_root.rglob(TASK_META_FILE)):
        meta = read_yaml_mapping(meta_path)
        task = _build_task(meta, meta_path.parent, root)
        if not task.id:
            warnings.append(f"{task.path}: no id, skipped")
            continue
        _check_task(task, warnings)
        if task.id in tasks:
            warnings.append(
                f"{task.path}: duplicate id '{task.id}', also in "
                f"{tasks[task.id].path}; the board marks both"
            )
            duplicates.append(task)
            continue
        tasks[task.id] = task
    return tasks, duplicates


def _build_task(meta: dict, directory: Path, root: Path) -> Task:
    return Task(
        id=_text(meta.get("id")),
        name=directory.name,
        title=_text(meta.get("title")),
        status=_text(meta.get("status")),
        milestone=_optional_text(meta.get("milestone")),
        epic=_optional_text(meta.get("epic")),
        depends_on=_text_list(meta.get("depends_on")),
        derives_from=_text_list(meta.get("derives_from")),
        components=_text_list(meta.get("components")),
        impact=_number(meta.get("impact")),
        confidence=_number(meta.get("confidence")),
        ease=_number(meta.get("ease")),
        ice=_number(meta.get("ICE")),
        path=directory.relative_to(root).as_posix(),
        description=_read_description(directory),
        meta=meta,
    )


def _read_description(directory: Path) -> str:
    """Read ``10-description.md``, or "" when the task has none."""
    path = directory / TASK_DESCRIPTION_FILE
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise RoadmapError(f"Cannot read {path}: {error}") from error


def _check_task(task: Task, warnings: list[str]) -> None:
    """Report the schema.yml consistency rules one task can break."""
    if task.status not in LIFECYCLE_ORDER:
        warnings.append(f"{task.path}: unknown status '{task.status}'")
    if not task.name.startswith(f"{task.id}-"):
        warnings.append(
            f"{task.path}: directory does not start with id '{task.id}'"
        )
    if not task.description:
        warnings.append(f"{task.path}: no {TASK_DESCRIPTION_FILE}")


def _load_milestones(root: Path,
                     warnings: list[str]) -> tuple[Milestone, ...]:
    milestones_root = root / "milestones"
    if not milestones_root.is_dir():
        warnings.append("no milestones directory; milestone order unused")
        return ()

    milestones = []
    for meta_path in sorted(milestones_root.rglob(MILESTONE_META_FILE)):
        meta = read_yaml_mapping(meta_path)
        directory = meta_path.parent
        milestone = Milestone(
            id=_text(meta.get("id")),
            name=directory.name,
            title=_text(meta.get("title")),
            status=_text(meta.get("status")),
            tasks=_text_list(meta.get("tasks")),
            path=directory.relative_to(root).as_posix(),
        )
        if milestone.status not in LIFECYCLE_ORDER:
            warnings.append(
                f"{milestone.path}: unknown status '{milestone.status}'"
            )
        milestones.append(milestone)
    return tuple(sorted(milestones, key=Milestone.order_key))


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _optional_text(value) -> str | None:
    text = _text(value)
    return text or None


def _text_list(value) -> tuple[str, ...]:
    """Read a YAML list of names, tolerating a null or a bare string."""
    if value is None:
        return ()
    if isinstance(value, str):
        return (value.strip(),)
    if isinstance(value, list):
        return tuple(_text(item) for item in value if _text(item))
    return ()


def _number(value) -> float | None:
    """Read a numeric metadata field, or None when absent or unusable.

    Missing values stay missing: a task without an ICE score must not
    rank as if it had scored zero.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
