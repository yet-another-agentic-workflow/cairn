"""The CSV view of the board: one row per task, every metadata field.

The execution files (``30-plan.md``, ``40-log.md``, ``50-result.md``) are
deliberately excluded: they are execution knowledge, not roadmap overview
data.
"""

from __future__ import annotations

import csv
from pathlib import Path

from .model import Roadmap, Task

# Column order for the fields schema.yml defines. Any meta field not
# listed here is still emitted, appended in sorted order, so that a new
# field added to a task never silently disappears from the overview.
KNOWN_FIELDS = [
    "id",
    "legacy_id",
    "title",
    "status",
    "epic",
    "milestone",
    "abstract",
    "components",
    "depends_on",
    "impact",
    "confidence",
    "ease",
    "ICE",
    "evidence_confidence",
    "consistency",
    "ai_confidence",
    "ai_confidence_reason",
    "tags",
    "owner",
    "created",
    "updated",
]

# Derived columns, not part of 00-meta.yml.
DERIVED_FIELDS = ["path", "description"]


def write_overview(roadmap: Roadmap, output_path: Path) -> list[str]:
    """Write every task to ``output_path``. Returns the columns used.

    Args:
        roadmap: the roadmap to describe.
        output_path: CSV file to write; its directory is created.

    Raises:
        OSError: the file could not be written.
    """
    tasks = sorted_tasks(roadmap)
    fields = build_fields(tasks)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for task in tasks:
            writer.writerow(build_row(task, fields))
    return fields


def sorted_tasks(roadmap: Roadmap) -> list[Task]:
    """Every task, in lifecycle order and then by ICE score."""
    return sorted(roadmap.tasks.values(), key=Task.overview_key)


def build_fields(tasks: list[Task]) -> list[str]:
    """Known columns first, then any extra meta field, then derived."""
    present = {name for task in tasks for name in task.meta}
    known = [name for name in KNOWN_FIELDS if name in present]
    extra = sorted(present - set(KNOWN_FIELDS))
    return known + extra + DERIVED_FIELDS


def build_row(task: Task, fields: list[str]) -> dict:
    values = {name: format_value(value)
              for name, value in task.meta.items()}
    values["path"] = task.path
    values["description"] = task.description
    return {name: values.get(name, "") for name in fields}


def format_value(value) -> str:
    """Render a YAML value as a single CSV cell.

    Lists become comma-separated, because ``depends_on`` and
    ``components`` are short and stay readable inline in a spreadsheet.
    """
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(format_value(item) for item in value)
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)
