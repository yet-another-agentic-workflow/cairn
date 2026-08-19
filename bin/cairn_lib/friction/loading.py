"""Reading the store: the reports on disk, and the ledger beside them.

The store is the one location that points outside the repository by
design, so the two failures worth telling apart are "this project
records no friction" — no ``friction.store`` at all — and "the store it
names is not there". Both are errors with the path in them; neither is
an empty inbox, which is a real and unremarkable answer.

Everything softer than that is a warning: a report with no frontmatter,
a missing field, a ledger that will not parse. A report is evidence
somebody wrote down, and dropping it because a field is absent loses the
one thing the inbox is for.
"""

from __future__ import annotations

from pathlib import Path

try:
    import yaml
except ImportError as error:  # pragma: no cover - environment problem
    raise SystemExit(
        "PyYAML is required. Install it with:\n"
        "  pip install pyyaml        (or: apt install python3-yaml)"
    ) from error

from .errors import FrictionError
from .model import Inbox, Ledger, Report

# What the store holds. Neither is a key: one directory is what a
# project points at, and its shape is the format's business.
REPORTS_DIRECTORY = "reports"
LEDGER_FILE = "ledger.yml"

# The frontmatter fence, and the fields a report carries.
FENCE = "---"
FIELDS = ("skill", "origin", "date")


def store_of(configuration) -> Path:
    """Where this project's inbox is.

    Raises:
        FrictionError: the project declares no ``friction.store``.
    """
    store = configuration.friction_store
    if store is None:
        raise FrictionError(
            "this project declares no friction.store in "
            ".cairn/cairn.yml, so there is no inbox to read; the store "
            "is a directory outside the checkout, and its shape is "
            "cairn's doc/friction/00-RULES.md"
        )
    # Resolved, because this one points out of the repository: the
    # declared '../keepclone-friction' would otherwise be printed with
    # the checkout still in it, and every report path under it too.
    return store.resolve()


def load_inbox(configuration) -> Inbox:
    """Every report in the store, and what the ledger has judged.

    Raises:
        FrictionError: no store is declared, or the declared one is not
            a directory.
    """
    store = store_of(configuration)
    if not store.is_dir():
        raise FrictionError(
            f"no friction store at {store}; it is declared in "
            f".cairn/cairn.yml and lives outside the checkout, so it "
            f"is created by hand and never committed"
        )
    warnings: list[str] = []
    reports = _load_reports(store, warnings)
    ledger = _load_ledger(store, warnings)
    return Inbox(store=store, reports=reports, ledger=ledger,
                 warnings=tuple(warnings))


def _load_reports(store: Path, warnings: list[str]) -> tuple[Report, ...]:
    """Every ``.md`` file in ``reports/``, read but not interpreted."""
    directory = store / REPORTS_DIRECTORY
    if not directory.is_dir():
        warnings.append(f"{directory} does not exist yet; no report "
                        f"has been written")
        return ()
    return tuple(_load_report(path, warnings)
                 for path in sorted(directory.glob("*.md")))


def _load_report(path: Path, warnings: list[str]) -> Report:
    """One report: its frontmatter, and the rest of the file verbatim."""
    text = path.read_text(encoding="utf-8")
    frontmatter, body = _split(text)
    declared = _parsed(frontmatter, path, warnings)
    for field in FIELDS:
        if not declared.get(field):
            warnings.append(f"{path}: no {field} in the frontmatter")
    return Report(
        id=path.stem,
        skill=str(declared.get("skill") or ""),
        origin=str(declared.get("origin") or ""),
        date=str(declared.get("date") or ""),
        path=path,
        body=body,
    )


def _split(text: str) -> tuple[str, str]:
    """The frontmatter and the body, cut at the closing fence.

    A file that opens with no fence is all body: it is still what
    somebody wrote, and the missing fields are reported one by one.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != FENCE:
        return "", text
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == FENCE:
            return ("\n".join(lines[1:index]),
                    "\n".join(lines[index + 1:]))
    return "\n".join(lines[1:]), ""


def _parsed(frontmatter: str, path: Path,
            warnings: list[str]) -> dict:
    """The frontmatter as a mapping, or nothing plus a warning."""
    if not frontmatter.strip():
        return {}
    try:
        content = yaml.safe_load(frontmatter)
    except yaml.YAMLError as error:
        warnings.append(f"{path}: frontmatter will not parse: {error}")
        return {}
    if not isinstance(content, dict):
        warnings.append(f"{path}: frontmatter is not a mapping")
        return {}
    return content


def _load_ledger(store: Path, warnings: list[str]) -> Ledger:
    """What the pass remembers, or nothing plus a warning.

    Only ``judged`` is read. ``items`` is the pass's own memory of what
    it decided, and a listing that consulted it would start filtering by
    opinion — which is exactly how a dismissed item that recurred stops
    being visible.
    """
    path = store / LEDGER_FILE
    if not path.is_file():
        warnings.append(f"no ledger at {path}; nothing is judged yet")
        return Ledger.empty()
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        warnings.append(f"{path}: {error}; reading it as empty")
        return Ledger.empty()
    if not isinstance(content, dict):
        warnings.append(f"{path} does not contain a YAML mapping; "
                        f"reading it as empty")
        return Ledger.empty()
    judged = content.get("judged") or []
    if not isinstance(judged, list):
        warnings.append(f"{path}: 'judged' is not a list; reading it "
                        f"as empty")
        judged = []
    return Ledger(version=str(content.get("version") or ""),
                  judged=frozenset(str(entry) for entry in judged))
