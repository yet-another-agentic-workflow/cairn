"""Render a recommendation for a human reader or for a machine."""

from __future__ import annotations

import textwrap

from .model import Roadmap
from .ranking import Candidate, Recommendation

# Skipped tasks are explanatory, not the point; a long list buries the
# recommendation the reader came for.
MAX_SKIPPED_SHOWN = 5

TEXT_WIDTH = 76


def render_text(recommendation: Recommendation, roadmap: Roadmap) -> str:
    """Human-readable report, in the roadmap's own vocabulary."""
    blocks = []
    if recommendation.candidate is None:
        blocks.append(f"No task can be recommended.\n\nReason:\n"
                      f"{recommendation.reason}")
    else:
        blocks.append(_render_recommendation(recommendation, roadmap))
    if recommendation.skipped:
        blocks.append(_render_skipped(recommendation.skipped))
    if roadmap.warnings:
        blocks.append(_render_warnings(roadmap.warnings))
    return "\n\n".join(blocks)


def _render_recommendation(recommendation: Recommendation,
                           roadmap: Roadmap) -> str:
    task = recommendation.candidate.task
    milestone = roadmap.milestone(task.milestone)
    fields = [
        ("Task", task.name),
        ("Title", task.title),
        ("Status", task.status),
        ("Milestone", _milestone_label(milestone)),
        ("Reason", textwrap.fill(recommendation.reason, TEXT_WIDTH)),
        ("Suggested action", task.suggested_action),
        ("Path", task.path),
    ]
    body = "\n\n".join(f"{label}:\n{value}" for label, value in fields)
    return f"Recommended next task:\n\n{body}"


def _milestone_label(milestone) -> str:
    if milestone is None:
        return "none"
    return f"{milestone.id} ({milestone.title})"


def _render_skipped(skipped: tuple[Candidate, ...]) -> str:
    shown = skipped[:MAX_SKIPPED_SHOWN]
    lines = ["Skipped:"]
    for candidate in shown:
        lines.append("")
        lines.append(candidate.task.name)
        lines.append("Reason:")
        lines.extend(f"  {blocker}" for blocker in candidate.blockers)
    remaining = len(skipped) - len(shown)
    if remaining > 0:
        lines.append("")
        lines.append(f"... and {remaining} more blocked by dependencies.")
    return "\n".join(lines)


def _render_warnings(warnings: tuple[str, ...]) -> str:
    lines = ["Warnings:"]
    lines.extend(f"  {warning}" for warning in warnings)
    return "\n".join(lines)


def build_payload(recommendation: Recommendation,
                  roadmap: Roadmap) -> dict:
    """Machine-readable report. ``task`` is null when none is possible."""
    payload: dict = {"task": None}
    if recommendation.candidate is not None:
        payload = _task_payload(recommendation.candidate, roadmap)
    payload["reason"] = recommendation.reason
    payload["skipped"] = [_skipped_payload(candidate)
                          for candidate in recommendation.skipped]
    payload["warnings"] = list(roadmap.warnings)
    return payload


def _task_payload(candidate: Candidate, roadmap: Roadmap) -> dict:
    task = candidate.task
    milestone = roadmap.milestone(task.milestone)
    return {
        "task": task.name,
        "id": task.id,
        "title": task.title,
        "status": task.status,
        "milestone": milestone.id if milestone else None,
        "epic": task.epic,
        "ICE": task.ice,
        "path": task.path,
        "recommended_action": task.suggested_action,
    }


def _skipped_payload(candidate: Candidate) -> dict:
    return {
        "task": candidate.task.name,
        "id": candidate.task.id,
        "status": candidate.task.status,
        "reasons": list(candidate.blockers),
    }
