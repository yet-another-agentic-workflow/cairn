"""Render a recommendation for a human reader or for a machine.

Both renderings carry the same three things beside the task: what was
skipped and why, whether the recommended task's plan has aged, and the
warnings — the roadmap's own and the aging check's, in one block,
because a reader does not care which module could not answer.
"""

from __future__ import annotations

import textwrap

from .aging import Aged, Aging
from .model import Roadmap
from .ranking import Candidate, Recommendation

# Skipped tasks are explanatory, not the point; a long list buries the
# recommendation the reader came for.
MAX_SKIPPED_SHOWN = 5

TEXT_WIDTH = 76


def render_text(recommendation: Recommendation, roadmap: Roadmap,
                aging: Aging) -> str:
    """Human-readable report, in the roadmap's own vocabulary."""
    blocks = []
    if recommendation.candidate is None:
        blocks.append(f"No task can be recommended.\n\nReason:\n"
                      f"{recommendation.reason}")
    else:
        blocks.append(_render_recommendation(recommendation, roadmap))
    if aging.findings:
        blocks.append(_render_aged(aging.findings))
    if recommendation.skipped:
        blocks.append(_render_skipped(recommendation.skipped))
    warnings = (*roadmap.warnings, *aging.warnings)
    if warnings:
        blocks.append(_render_warnings(warnings))
    return "\n\n".join(blocks)


def _render_aged(findings: tuple[Aged, ...]) -> str:
    """Under the recommendation, because it is about that task.

    Above ``Skipped:``, which is explanatory: this one says the plan a
    reader is about to follow may no longer describe the work.
    """
    lines = ["Aged plan:"]
    lines.extend(f"  {finding.line}" for finding in findings)
    return "\n".join(lines)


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


def build_payload(recommendation: Recommendation, roadmap: Roadmap,
                  aging: Aging) -> dict:
    """Machine-readable report. ``task`` is null when none is possible."""
    payload: dict = {"task": None}
    if recommendation.candidate is not None:
        payload = _task_payload(recommendation.candidate, roadmap)
    payload["reason"] = recommendation.reason
    payload["skipped"] = [_skipped_payload(candidate)
                          for candidate in recommendation.skipped]
    payload["aged"] = [_aged_payload(finding)
                       for finding in aging.findings]
    payload["warnings"] = [*roadmap.warnings, *aging.warnings]
    return payload


def _aged_payload(finding: Aged) -> dict:
    """The fields rather than the line, so a caller compares dates."""
    return {
        "id": finding.task_id,
        "plan_committed": finding.plan_date,
        "neighbour": finding.neighbour_id,
        "file": finding.neighbour_file,
        "file_committed": finding.neighbour_date,
    }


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
