"""Tests for the arch group: the loader, the rules, and the command.

Fixtures are written into a temporary registry that carries this
repository's real ``schema.yml`` with one substitution — its
``registries:`` block, which names directories that only exist here. The
field vocabulary a rule is checked against is therefore the one that
ships, and a fixture only has to break the one rule it is about.

The backstops at the bottom run over this repository itself, for the
reason ``test_adr.py`` carries its own: the pre-commit hook misses a
commit made with ``--no-verify`` and every clone where nobody turned it
on. Every backstop reads.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.adr.globs import matches  # noqa: E402
from cairn_lib.arch import checking  # noqa: E402
from cairn_lib.arch.cli import EXIT_FINDINGS  # noqa: E402
from cairn_lib.arch.errors import ArchError  # noqa: E402
from cairn_lib.arch.loading import (  # noqa: E402
    SCHEMA_FILE,
    TRAP_SCHEMA_FILE,
    load_architecture,
)
from cairn_lib.cli import main  # noqa: E402
from cairn_lib.exits import EXIT_OK  # noqa: E402
from cairn_lib.repository import REPOSITORY_ROOT, tracked_files  # noqa: E402

SCHEMA = REPOSITORY_ROOT / SCHEMA_FILE
TRAP_SCHEMA = REPOSITORY_ROOT / TRAP_SCHEMA_FILE

REGISTRY = "doc/slices"

# The fixture registry: one component, a source root and a test root, so
# that the rule about what `may_depend_on` governs has both to describe.
REGISTRIES = {
    "component": {
        "directory": f"{REGISTRY}/",
        "source_roots": ["src"],
        "test_roots": ["test"],
    },
}

# What a fixture's globs are matched against. A corpus without a git
# repository under it can still be asked every rule that joins against
# what is tracked.
TRACKED = ("src/notes/note.dart", "src/notes/data/notes_table.dart",
           "src/sync/sync.dart", "src/sync/domain/record_kind.dart",
           "test/notes/note_test.dart", "test/sync/sync_test.dart",
           "doc/slices/notes/notes.md", "doc/slices/sync/sync.md",
           "doc/slices/notes/editor/editor.md",
           "src/notes/editor/editor.dart")

DROP = object()

# A trap, and the ways of getting one wrong. Each is written into a page
# that carries a title of its own, so the fenced block starts on line 5.
TRAP_PAGE = "doc/architecture/theming.md"

WELL_FORMED_BLOCK = """\
```yaml
trap:
  binds:
    - src/notes/note.dart
```

A shared colour role is not a shared colour: Material tints the bar and
not the body behind it.
"""

WELL_FORMED = f"""\
### AppBar applies surfaceTint at elevation 3

{WELL_FORMED_BLOCK}"""

GONE = WELL_FORMED.replace("src/notes/note.dart", "src/notes/gone.dart")

UNPARSABLE = """\
### AppBar applies surfaceTint at elevation 3

```yaml
trap:
  binds: [unclosed
```
"""

NO_BINDS = """\
### AppBar applies surfaceTint at elevation 3

```yaml
trap:
  binds:
```
"""

EMPTY_BINDS = """\
### AppBar applies surfaceTint at elevation 3

```yaml
trap:
  binds: []
```
"""

UNKNOWN_KEY = """\
### AppBar applies surfaceTint at elevation 3

```yaml
trap:
  binds:
    - src/notes/note.dart
  severity: high
```
"""

# A `yaml` block is an example until its top-level key says otherwise.
# The prose names the key, so the page is read rather than skipped.
AN_EXAMPLE = """\
### How a slice is written

```yaml
id: notes
owns:
  - src/notes/**
```

The `trap:` key is what marks a block, and this one carries none.
"""

# The page that explains the format. Fences nest by length, so the inner
# block is content of the outer fence and declares nothing.
QUOTED = """\
### How a trap is written

````text
### AppBar applies surfaceTint at elevation 3

```yaml
trap:
  binds:
    - src/notes/note.dart
```
````
"""

NOTES = {
    "id": "notes",
    "title": "Notes, and the editor",
    "owns": ["src/notes/**", "test/notes/**"],
    "may_depend_on": [],
    "approved_exceptions": [],
    "doc": ["doc/slices/notes/notes.md"],
}

SYNC = {
    "id": "sync",
    "title": "The wire",
    "owns": ["src/sync/**", "test/sync/**"],
    "may_depend_on": [],
    "approved_exceptions": [],
    "doc": ["doc/slices/sync/sync.md"],
}


def meta(base: dict, **overrides) -> str:
    """One meta.yml, with every field overridable and droppable."""
    fields = {name: value
              for name, value in {**base, **overrides}.items()
              if value is not DROP}
    return yaml.safe_dump(fields, sort_keys=False, allow_unicode=True)


def depends(slice_id: str, *via, why: str = "Because it needs it.",
            **overrides) -> dict:
    return {"slice": slice_id, "via": list(via), "why": why, **overrides}


def exception(imported: str, why: str = "Tolerated for now.",
              **overrides) -> dict:
    return {"import": imported, "why": why, **overrides}


def write_registry(files: dict[str, str],
                   registries: dict | None = None) -> Path:
    """A temporary registry carrying this repository's own vocabulary.

    Both schemas are copied, the slice one with its ``registries:``
    block replaced. The trap format is copied unchanged: its roots are
    documentation directories, which a fixture can create as easily as
    this repository has them.
    """
    root = Path(tempfile.mkdtemp())
    schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
    schema["registries"] = registries or REGISTRIES
    (root / SCHEMA_FILE).parent.mkdir(parents=True)
    (root / SCHEMA_FILE).write_text(yaml.safe_dump(schema),
                                    encoding="utf-8")
    (root / TRAP_SCHEMA_FILE).parent.mkdir(parents=True)
    shutil.copyfile(TRAP_SCHEMA, root / TRAP_SCHEMA_FILE)
    (root / REGISTRY).mkdir(parents=True)
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def both_slices(**overrides) -> dict[str, str]:
    """The two-slice registry most rules are checked against."""
    return {f"{REGISTRY}/notes/meta.yml": meta(NOTES, **overrides),
            f"{REGISTRY}/sync/meta.yml": meta(SYNC)}


def messages(findings) -> list[str]:
    return [finding.message for finding in findings]


def rules(findings) -> list[str]:
    return [finding.rule for finding in findings]


class RegistryTestCase(unittest.TestCase):
    """A temporary registry, thrown away after each test."""

    def architecture(self, files: dict[str, str],
                     registries: dict | None = None,
                     sources: dict[str, str] | None = None,
                     tracked=()):
        root = write_registry(files, registries)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        for name, text in (sources or {}).items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return load_architecture(root, tracked)

    def check(self, files: dict[str, str], tracked=TRACKED, **kwargs):
        architecture = self.architecture(files, tracked=tracked, **kwargs)
        return checking.check(architecture, tracked)

    def check_slice(self, tracked=TRACKED, **overrides):
        """The two-slice registry with one field of `notes` changed."""
        return self.check(both_slices(**overrides), tracked)


class LoadingTest(RegistryTestCase):

    def test_it_reads_every_directory_of_a_registry_as_a_slice(self):
        architecture = self.architecture(both_slices())

        self.assertEqual([entry.id for entry in architecture.slices],
                         ["notes", "sync"])

    def test_a_slice_knows_which_registry_it_is_in(self):
        architecture = self.architecture(both_slices())

        self.assertEqual(architecture.slice("component", "notes").registry,
                         "component")

    def test_the_same_id_in_two_registries_is_two_slices(self):
        architecture = self.architecture(
            {f"{REGISTRY}/notes/meta.yml": meta(NOTES),
             "other/slices/notes/meta.yml": meta(NOTES)},
            registries={**REGISTRIES,
                        "second": {"directory": "other/slices/",
                                   "source_roots": ["other/src"]}})

        self.assertEqual(len(architecture.slices), 2)
        self.assertIsNotNone(architecture.slice("second", "notes"))

    def test_a_directory_inside_a_slice_is_read_as_its_child(self):
        architecture = self.architecture({
            **both_slices(),
            f"{REGISTRY}/notes/editor/meta.yml": meta(
                NOTES, id="editor", owns=["src/notes/editor/**"],
                doc=["doc/slices/notes/editor/editor.md"]),
        })
        child = architecture.slice("component", "editor")

        self.assertEqual(child.parent_id, "notes")
        self.assertEqual(architecture.parent(child).id, "notes")
        self.assertEqual(architecture.ancestors(child)[0].id, "notes")

    def test_a_top_level_slice_has_no_parent(self):
        architecture = self.architecture(both_slices())

        self.assertIsNone(
            architecture.parent(architecture.slice("component", "notes")))

    def test_a_meta_that_will_not_parse_is_reported_not_skipped(self):
        architecture = self.architecture({
            f"{REGISTRY}/notes/meta.yml": "id: [unclosed\n",
        })

        self.assertIn("will not parse",
                      architecture.unreadable[0].reason)

    def test_a_directory_with_no_meta_is_reported(self):
        architecture = self.architecture({
            f"{REGISTRY}/notes/notes.md": "# notes\n",
        })

        self.assertIn("no meta.yml", architecture.unreadable[0].reason)

    def test_the_vocabulary_comes_from_the_schema(self):
        architecture = self.architecture(both_slices())

        self.assertIn("owns", architecture.vocabulary.required_fields)
        self.assertIn("why",
                      architecture.vocabulary.required_dependency_fields)

    def test_a_registry_directory_that_is_not_there_is_refused(self):
        with self.assertRaises(ArchError) as refusal:
            self.architecture(
                {}, registries={"component": {"directory": "nowhere/"}})

        self.assertIn("not a directory", str(refusal.exception))


class CheckFileRulesTest(RegistryTestCase):

    def test_a_well_formed_registry_has_no_findings(self):
        self.assertEqual(messages(self.check(both_slices())), [])

    def test_an_id_that_disagrees_with_its_directory(self):
        findings = self.check_slice(id="editor")

        self.assertEqual(rules(findings)[0], "file")
        self.assertIn("directory called 'notes'", messages(findings)[0])

    def test_a_slice_with_no_page_beside_its_fields(self):
        findings = self.check(
            both_slices(),
            tracked=tuple(path for path in TRACKED
                          if path != "doc/slices/notes/notes.md"))

        self.assertIn("no notes.md beside meta.yml",
                      " ".join(messages(findings)))

    def test_a_file_that_could_not_be_read_is_a_finding(self):
        findings = self.check({f"{REGISTRY}/notes/meta.yml": "- a\n- b\n"})

        self.assertEqual(rules(findings)[0], "file")

    def test_an_id_two_directories_claim(self):
        findings = self.check({
            **both_slices(),
            f"{REGISTRY}/sync/notes/meta.yml": meta(
                NOTES, owns=["src/sync/notes/**"],
                doc=["doc/slices/notes/notes.md"]),
        })

        self.assertIn("is already claimed by",
                      " ".join(messages(findings)))


class CheckFieldRulesTest(RegistryTestCase):

    def test_a_required_field_that_is_missing(self):
        findings = self.check_slice(title=DROP)

        self.assertIn("no title:", messages(findings)[0])

    def test_a_field_the_schema_does_not_declare(self):
        findings = self.check_slice(patterns=["module"])

        self.assertIn("unknown field 'patterns'", messages(findings)[0])

    def test_a_slice_owning_nothing(self):
        findings = self.check_slice(owns=[])

        self.assertIn("owns: has 0 entries", messages(findings)[0])

    def test_a_dependency_with_no_reason(self):
        findings = self.check_slice(
            may_depend_on=[depends("sync", "src/sync/domain/**",
                                   why="")])

        self.assertIn("no why:", messages(findings)[0])

    def test_a_dependency_that_goes_through_nothing(self):
        findings = self.check_slice(may_depend_on=[depends("sync")])

        self.assertIn("via has 0 entries", messages(findings)[0])

    def test_a_dependency_field_the_schema_does_not_declare(self):
        findings = self.check_slice(may_depend_on=[
            depends("sync", "src/sync/**", direction="one-way")])

        self.assertIn("unknown field 'direction'", messages(findings)[0])

    def test_a_dependency_on_a_slice_that_is_not_there(self):
        findings = self.check_slice(
            may_depend_on=[depends("labels", "src/labels/**")])

        self.assertIn("is no slice of the component registry",
                      messages(findings)[0])

    def test_a_dependency_on_the_slice_itself(self):
        findings = self.check_slice(
            may_depend_on=[depends("notes", "src/notes/**")])

        self.assertIn("names this slice itself", messages(findings)[0])

    def test_the_same_slice_named_by_two_edges(self):
        findings = self.check_slice(may_depend_on=[
            depends("sync", "src/sync/domain/**"),
            depends("sync", "src/sync/sync.dart"),
        ])

        self.assertIn("twice", " ".join(messages(findings)))

    def test_an_exception_with_no_reason(self):
        findings = self.check_slice(approved_exceptions=[
            exception("src/sync/sync.dart", why="")])

        self.assertIn("no why:", messages(findings)[0])


class CheckCoverageRulesTest(RegistryTestCase):

    def test_a_tracked_path_no_slice_owns(self):
        findings = self.check(
            {f"{REGISTRY}/notes/meta.yml": meta(NOTES)})

        self.assertIn("coverage", rules(findings))
        self.assertIn("no slice of the component registry owns",
                      " ".join(messages(findings)))

    def test_a_path_outside_every_root_is_not_its_business(self):
        findings = self.check(both_slices(),
                              tracked=(*TRACKED, "tool/build.py"))

        self.assertEqual(messages(findings), [])

    def test_two_slices_owning_one_path(self):
        findings = self.check({
            **both_slices(),
            f"{REGISTRY}/sync/meta.yml": meta(
                SYNC, owns=["src/**", "test/**"]),
        })

        self.assertIn("is owned by notes, sync",
                      " ".join(messages(findings)))

    def test_a_child_narrowing_its_parent_is_not_a_conflict(self):
        findings = self.check({
            **both_slices(),
            f"{REGISTRY}/notes/editor/meta.yml": meta(
                NOTES, id="editor", owns=["src/notes/editor/**"],
                doc=["doc/slices/notes/editor/editor.md"]),
        })

        self.assertEqual(messages(findings), [])

    def test_a_child_owning_something_outside_its_parent(self):
        findings = self.check({
            **both_slices(),
            f"{REGISTRY}/notes/editor/meta.yml": meta(
                NOTES, id="editor",
                owns=["src/notes/editor/**", "src/sync/sync.dart"],
                doc=["doc/slices/notes/editor/editor.md"]),
        })

        self.assertEqual(rules(findings), ["owns", "owns"])
        self.assertIn("its parent 'notes' does not",
                      messages(findings)[0])


class CheckPortRulesTest(RegistryTestCase):

    def test_a_via_that_matches_nothing(self):
        findings = self.check_slice(
            may_depend_on=[depends("sync", "src/sync/nowhere/**")])

        self.assertEqual(rules(findings), ["ports"])
        self.assertIn("names nothing that exists", messages(findings)[0])

    def test_a_via_naming_a_path_the_target_does_not_own(self):
        findings = self.check_slice(
            may_depend_on=[depends("sync", "src/notes/note.dart")])

        self.assertIn("which 'sync' does not own", messages(findings)[0])

    def test_a_via_the_target_owns_is_no_finding(self):
        findings = self.check_slice(
            may_depend_on=[depends("sync", "src/sync/domain/**")])

        self.assertEqual(messages(findings), [])

    def test_a_class_is_resolved_by_the_file_named_after_it(self):
        findings = self.check(
            {f"{REGISTRY}/notes/meta.yml": meta(
                NOTES, may_depend_on=[depends("sync", "com.a.RecordKind")]),
             f"{REGISTRY}/sync/meta.yml": meta(
                 SYNC, owns=["src/com/a/**"],
                 doc=["doc/slices/sync/sync.md"])},
            tracked=("src/com/a/RecordKind.kt", "doc/slices/notes/notes.md",
                     "doc/slices/sync/sync.md", "src/notes/note.dart",
                     "test/notes/note_test.dart"))

        self.assertEqual(messages(findings), [])

    def test_a_class_is_resolved_by_a_declaration_inside_another_file(self):
        """Kotlin lets a file hold more than one class, and this
        repository's ports rely on it."""
        findings = self.check(
            {f"{REGISTRY}/notes/meta.yml": meta(
                NOTES,
                may_depend_on=[depends("sync", "com.a.SyncClosed")]),
             f"{REGISTRY}/sync/meta.yml": meta(
                 SYNC, owns=["src/com/a/**"],
                 doc=["doc/slices/sync/sync.md"])},
            tracked=("src/com/a/SyncService.kt",
                     "doc/slices/notes/notes.md",
                     "doc/slices/sync/sync.md", "src/notes/note.dart",
                     "test/notes/note_test.dart"),
            sources={"src/com/a/SyncService.kt":
                     "class SyncClosed : RuntimeException()\n"})

        self.assertEqual(messages(findings), [])

    def test_a_class_no_file_declares(self):
        findings = self.check(
            {f"{REGISTRY}/notes/meta.yml": meta(
                NOTES, may_depend_on=[depends("sync", "com.a.Gone")]),
             f"{REGISTRY}/sync/meta.yml": meta(
                 SYNC, owns=["src/com/a/**"],
                 doc=["doc/slices/sync/sync.md"])},
            tracked=("src/com/a/SyncService.kt",
                     "doc/slices/notes/notes.md",
                     "doc/slices/sync/sync.md", "src/notes/note.dart",
                     "test/notes/note_test.dart"),
            sources={"src/com/a/SyncService.kt": "class SyncService\n"})

        self.assertIn("names nothing that exists", messages(findings)[0])

    def test_an_exception_importing_nothing_that_exists(self):
        findings = self.check_slice(
            approved_exceptions=[exception("src/sync/gone.dart")])

        self.assertIn("names nothing that exists", messages(findings)[0])

    def test_an_exception_from_a_path_the_slice_does_not_own(self):
        findings = self.check_slice(approved_exceptions=[
            exception("src/sync/sync.dart", **{"from": "src/sync/sync.dart"})])

        self.assertIn("is not a path this slice owns",
                      messages(findings)[0])

    def test_an_exception_from_a_path_it_owns_is_no_finding(self):
        findings = self.check_slice(approved_exceptions=[
            exception("src/sync/sync.dart",
                      **{"from": "src/notes/note.dart"})])

        self.assertEqual(messages(findings), [])


class CheckChildRulesTest(RegistryTestCase):

    def child(self, **overrides):
        return self.check({
            f"{REGISTRY}/notes/meta.yml": meta(NOTES),
            f"{REGISTRY}/sync/meta.yml": meta(SYNC),
            f"{REGISTRY}/notes/editor/meta.yml": meta(
                NOTES, id="editor", owns=["src/notes/editor/**"],
                doc=["doc/slices/notes/editor/editor.md"], **overrides),
        })

    def test_a_child_reaching_what_its_parent_may_not(self):
        findings = self.child(
            may_depend_on=[depends("sync", "src/sync/domain/**")])

        self.assertIn("children", rules(findings))
        self.assertIn("its parent 'notes' may not depend on",
                      " ".join(messages(findings)))

    def test_a_child_may_depend_on_the_parent_it_sits_inside(self):
        findings = self.child(
            may_depend_on=[depends("notes", "src/notes/note.dart")])

        self.assertEqual(messages(findings), [])


class CheckDocRulesTest(RegistryTestCase):

    def test_a_doc_path_that_is_not_tracked(self):
        findings = self.check_slice(
            doc=["doc/slices/notes/notes.md", "doc/moved.md"])

        self.assertEqual(rules(findings), ["docs"])
        self.assertIn("is not a tracked file", messages(findings)[0])

    def test_without_a_tracked_list_the_joins_say_nothing(self):
        findings = self.check_slice(tracked=(),
                                    doc=["doc/moved.md"],
                                    owns=["nowhere/**"])

        self.assertEqual(messages(findings), [])


class TrapTestCase(RegistryTestCase):
    """A trap written into a page of the fixture registry's repository.

    The trap format is copied from this repository unchanged, so the
    roots and the two exclusions a fixture uses are the ones that ship.
    """

    def page(self, body: str) -> str:
        return f"# Theming\n\n{body}\n"

    def traps(self, body: str, path: str = TRAP_PAGE):
        architecture = self.architecture(
            {**both_slices(), path: self.page(body)},
            tracked=(*TRACKED, path))
        return architecture.traps

    def trap_findings(self, body: str, path: str = TRAP_PAGE):
        return self.check({**both_slices(), path: self.page(body)},
                          tracked=(*TRACKED, path))


class TrapLoadingTest(TrapTestCase):

    def test_a_block_carries_its_heading_its_binding_and_its_prose(self):
        found = self.traps(WELL_FORMED)[0]

        self.assertEqual(found.title,
                         "AppBar applies surfaceTint at elevation 3")
        self.assertEqual(found.anchor,
                         "appbar-applies-surfacetint-at-elevation-3")
        self.assertEqual(found.binds, ("src/notes/note.dart",))
        self.assertIn("shared colour role", found.body)
        self.assertEqual(found.link, f"{TRAP_PAGE}#{found.anchor}")

    def test_a_loaded_trap_answers_about_the_path_it_binds(self):
        """The question `cairn context` asks of every trap it loads."""
        found = self.traps(WELL_FORMED)[0]

        self.assertEqual(found.binding_globs("src/notes/note.dart"),
                         ("src/notes/note.dart",))
        self.assertEqual(found.binding_globs("src/sync/sync.dart"), ())

    def test_a_yaml_block_that_is_not_a_trap_is_not_one(self):
        self.assertEqual(self.traps(AN_EXAMPLE), ())

    def test_a_block_inside_a_longer_fence_is_quoted_not_declared(self):
        """A page explaining the format must not register a trap."""
        self.assertEqual(self.traps(QUOTED), ())

    def test_a_block_in_an_excluded_directory_is_neither(self):
        # The task directory is spelled without an id on purpose: a
        # tracked file naming one is a `task check` finding.
        for path in ("doc/design-notes/a-note.md",
                     "doc/roadmap/tasks/a-task/30-plan.md"):
            with self.subTest(path=path):
                self.assertEqual(self.traps(WELL_FORMED, path), ())
                self.assertEqual(messages(
                    self.trap_findings(WELL_FORMED, path)), [])


class CheckTrapRulesTest(TrapTestCase):

    def test_a_well_formed_trap_is_no_finding(self):
        self.assertEqual(messages(self.trap_findings(WELL_FORMED)), [])

    def test_a_block_that_will_not_parse(self):
        findings = self.trap_findings(UNPARSABLE)

        self.assertEqual(rules(findings), ["traps"])
        self.assertIn("will not parse", messages(findings)[0])

    def test_a_block_with_no_binds(self):
        findings = self.trap_findings(NO_BINDS)

        self.assertIn("no binds:", messages(findings)[0])

    def test_a_block_whose_binds_is_empty(self):
        findings = self.trap_findings(EMPTY_BINDS)

        self.assertIn("no binds:", messages(findings)[0])

    def test_a_key_the_format_does_not_declare(self):
        findings = self.trap_findings(UNKNOWN_KEY)

        self.assertIn("unknown field 'severity'", messages(findings)[0])

    def test_a_glob_that_matches_no_tracked_file(self):
        findings = self.trap_findings(GONE)

        self.assertIn("matches no tracked file", messages(findings)[0])

    def test_a_block_with_no_heading_above_it(self):
        findings = self.check(
            {**both_slices(), TRAP_PAGE: WELL_FORMED_BLOCK},
            tracked=(*TRACKED, TRAP_PAGE))

        self.assertIn("no heading above the block", messages(findings)[0])

    def test_a_block_in_a_file_no_root_covers(self):
        findings = self.trap_findings(WELL_FORMED, "src/notes/theming.md")

        self.assertEqual(rules(findings), ["traps"])
        self.assertIn("surfaced by nothing", messages(findings)[0])

    def test_a_finding_names_the_file_and_the_line(self):
        findings = self.trap_findings(GONE)

        self.assertEqual(findings[0].path, f"{TRAP_PAGE}:5")


class CommandTest(unittest.TestCase):
    """The command, driven through the top-level parser.

    It reads this repository, which is the registry it is about; it takes
    no directory, for the same reason ``adr check`` takes no corpus.
    """

    def run_command(self, *argv) -> tuple[int, str]:
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue()

    def test_check_over_this_repository_finds_nothing(self):
        code, output = self.run_command("arch", "check")

        self.assertEqual(code, EXIT_OK)
        self.assertIn("no findings", output)

    def test_check_json_parses(self):
        _, output = self.run_command("arch", "check", "--json")

        self.assertEqual(json.loads(output)["findings"], [])

    def test_a_finding_is_an_answer_not_a_failure(self):
        self.assertEqual(EXIT_FINDINGS, 2)


class BackstopTest(unittest.TestCase):
    """The hook misses --no-verify and every clone without it.

    These run the real check over this repository, and they read.
    """

    def setUp(self):
        self.tracked = tuple(path.as_posix()
                             for path in tracked_files(REPOSITORY_ROOT))
        self.architecture = load_architecture(REPOSITORY_ROOT,
                                              self.tracked)

    def test_both_registries_describe_what_is_there(self):
        findings = checking.check(self.architecture, self.tracked)

        self.assertEqual([str(finding) for finding in findings], [])

    def test_every_declared_root_is_a_path_this_repository_holds(self):
        """A root nothing matches would make coverage vacuously true."""
        for registry in self.architecture.registries:
            for root in registry.roots:
                with self.subTest(root=root):
                    self.assertTrue(
                        any(path.startswith(f"{root}/")
                            for path in self.tracked),
                        f"{root} holds nothing this repository tracks")

    def test_every_slice_carries_both_halves(self):
        self.assertEqual(len(self.architecture.slices), 16)
        for entry in self.architecture.slices:
            with self.subTest(slice=entry.path):
                page = f"{entry.directory}/{entry.id}.md"
                self.assertIn(page, self.tracked)
                self.assertEqual(entry.doc[0], page)

    def test_every_trap_this_repository_holds_binds_a_tracked_path(self):
        """Empty until D012 re-files them, and not vacuous even then.

        A trap binding a path that moved is a trap nobody is shown
        again, which is the one failure the binding exists to prevent.
        """
        for trap in self.architecture.traps:
            for glob in trap.binds:
                with self.subTest(trap=trap.location, glob=glob):
                    self.assertTrue(
                        any(matches(glob, path)
                            for path in self.tracked),
                        f"{trap.location}: binds '{glob}', which "
                        f"matches nothing this repository tracks")

    def test_every_scanned_root_is_a_directory_this_repository_holds(self):
        """A root nothing matches would make the placement rule
        vacuous."""
        for root in self.architecture.trap_format.roots:
            with self.subTest(root=root):
                self.assertTrue(
                    any(path.startswith(f"{root}/")
                        for path in self.tracked),
                    f"{root} holds nothing this repository tracks")

    def test_the_exception_count_is_the_number_that_only_shrinks(self):
        """Two, both on the client, both reaching into a data/ layer.

        This is a ratchet rather than a fact: raising it is a decision,
        and the test is where that decision has to be made deliberately.
        """
        exceptions = [(entry.registry, entry.id, one.imported)
                      for entry in self.architecture.slices
                      for one in entry.approved_exceptions]

        self.assertEqual(len(exceptions), 2, exceptions)


if __name__ == "__main__":
    unittest.main()
