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
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.adr.globs import matches  # noqa: E402
from cairn_lib.arch import checking, imports, ports  # noqa: E402
from cairn_lib.arch.cli import EXIT_FINDINGS  # noqa: E402
from cairn_lib.arch.errors import ArchError  # noqa: E402
from cairn_lib.arch.loading import (  # noqa: E402
    SCHEMA_FILE,
    TRAP_SCHEMA_FILE,
    load_architecture,
)
from cairn_lib.cli import main  # noqa: E402
from cairn_lib.configuration import (  # noqa: E402
    Configuration,
    for_directory,
)
from cairn_lib.documents import parse, render  # noqa: E402
from cairn_lib.exits import EXIT_OK  # noqa: E402
from cairn_lib.repository import present_files  # noqa: E402

# The fixture project this suite is run against: two slices, one edge
# through a declared port, one trap, and the files for them to be about.
# cairn ships without a project of its own, and a suite that read
# whichever repository it happened to sit in would assert about somebody
# else's registries.
PROJECT = Path(__file__).resolve().parent / "project"
HERE = for_directory(PROJECT)

SCHEMA = HERE.slices
TRAP_SCHEMA = HERE.traps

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
# the files a working tree holds.
PRESENT = ("src/notes/note.dart", "src/notes/data/notes_table.dart",
           "src/sync/sync.dart", "src/sync/domain/record_kind.dart",
           "test/notes/note_test.dart", "test/sync/sync_test.dart",
           "doc/slices/notes/notes.md", "doc/slices/sync/sync.md",
           "doc/slices/notes/editor/editor.md",
           "src/notes/editor/editor.dart")

DROP = object()

# What `notes` writes when it reaches `sync`. The fixture registry is
# Dart, so an import is a path relative to the file that writes it.
CROSSES = "import '../sync/domain/record_kind.dart';\n"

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
    return render(fields)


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
    schema = parse(SCHEMA.read_text(encoding="utf-8"))
    schema["registries"] = registries or REGISTRIES
    (root / SCHEMA_FILE).parent.mkdir(parents=True)
    (root / SCHEMA_FILE).write_text(render(schema),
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
                     present=()):
        root = write_registry(files, registries)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        for name, text in (sources or {}).items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return load_architecture(Configuration.defaults(root),
                                 present)

    def check(self, files: dict[str, str], present=PRESENT, **kwargs):
        architecture = self.architecture(files, present=present, **kwargs)
        return checking.check(architecture, present)

    def check_slice(self, present=PRESENT, sources=None, **overrides):
        """The two-slice registry with one field of `notes` changed."""
        return self.check(both_slices(**overrides), present,
                          sources=sources)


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
            present=tuple(path for path in PRESENT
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

    def test_a_path_under_a_root_that_no_slice_owns(self):
        findings = self.check(
            {f"{REGISTRY}/notes/meta.yml": meta(NOTES)})

        self.assertIn("coverage", rules(findings))
        self.assertIn("no slice of the component registry owns",
                      " ".join(messages(findings)))

    def test_a_path_outside_every_root_is_not_its_business(self):
        findings = self.check(both_slices(),
                              present=(*PRESENT, "tool/build.py"))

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
            sources={"src/notes/note.dart": CROSSES},
            may_depend_on=[depends("sync", "src/sync/domain/**")])

        self.assertEqual(messages(findings), [])

    def test_a_class_is_resolved_by_the_file_named_after_it(self):
        findings = self.check(
            {f"{REGISTRY}/notes/meta.yml": meta(
                NOTES, may_depend_on=[depends("sync", "com.a.RecordKind")]),
             f"{REGISTRY}/sync/meta.yml": meta(
                 SYNC, owns=["src/com/a/**"],
                 doc=["doc/slices/sync/sync.md"])},
            present=("src/com/a/RecordKind.kt", "doc/slices/notes/notes.md",
                     "doc/slices/sync/sync.md", "src/notes/note.kt",
                     "test/notes/note_test.dart"),
            sources={"src/notes/note.kt": "import com.a.RecordKind\n"})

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
            present=("src/com/a/SyncService.kt",
                     "doc/slices/notes/notes.md",
                     "doc/slices/sync/sync.md", "src/notes/note.kt",
                     "test/notes/note_test.dart"),
            sources={"src/com/a/SyncService.kt":
                     "class SyncClosed : RuntimeException()\n",
                     "src/notes/note.kt": "import com.a.SyncClosed\n"})

        self.assertEqual(messages(findings), [])

    def test_a_class_no_file_declares(self):
        findings = self.check(
            {f"{REGISTRY}/notes/meta.yml": meta(
                NOTES, may_depend_on=[depends("sync", "com.a.Gone")]),
             f"{REGISTRY}/sync/meta.yml": meta(
                 SYNC, owns=["src/com/a/**"],
                 doc=["doc/slices/sync/sync.md"])},
            present=("src/com/a/SyncService.kt",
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
        findings = self.check_slice(
            sources={"src/notes/note.dart": "import '../sync/sync.dart';\n"},
            approved_exceptions=[
                exception("src/sync/sync.dart",
                          **{"from": "src/notes/note.dart"})])

        self.assertEqual(messages(findings), [])


class CheckImportRulesTest(RegistryTestCase):
    """An import, read against the rule the registry writes down."""

    def imports(self, statement: str = CROSSES, **overrides):
        return self.check_slice(
            sources={"src/notes/note.dart": statement}, **overrides)

    def test_an_import_the_edge_permits_is_no_finding(self):
        findings = self.imports(
            may_depend_on=[depends("sync", "src/sync/domain/**")])

        self.assertEqual(messages(findings), [])

    def test_an_import_across_a_boundary_with_no_edge(self):
        findings = self.imports()

        self.assertEqual(rules(findings), ["imports"])
        self.assertIn("is an edge the registry does not declare",
                      messages(findings)[0])

    def test_a_violation_names_the_file_and_the_line(self):
        findings = self.imports(f"// a note\n\n{CROSSES}")

        self.assertEqual(findings[0].path, "src/notes/note.dart:3")

    def test_an_import_past_the_via_the_edge_names(self):
        findings = self.imports(
            may_depend_on=[depends("sync", "src/sync/sync.dart")])

        self.assertIn("which no via of may_depend_on 'sync' covers",
                      messages(findings)[0])

    def test_a_violation_refuses_a_commit(self):
        findings = self.imports()

        self.assertEqual(checking.errors(findings), findings)

    def test_an_import_an_exception_covers(self):
        findings = self.imports(approved_exceptions=[exception(
            "src/sync/domain/record_kind.dart",
            **{"from": "src/notes/note.dart"})])

        self.assertEqual(messages(findings), [])

    def test_an_exception_from_another_file_does_not_cover_it(self):
        """`from` narrows an exception to the file that writes it."""
        findings = self.imports(approved_exceptions=[exception(
            "src/sync/domain/record_kind.dart",
            **{"from": "src/notes/data/notes_table.dart"})])

        self.assertIn("imports", rules(findings))

    def test_an_import_inside_the_slice_is_not_a_crossing(self):
        findings = self.imports("import 'data/notes_table.dart';\n")

        self.assertEqual(messages(findings), [])

    def test_the_sdk_and_a_dependency_are_not_crossings(self):
        findings = self.imports("import 'dart:async';\n"
                                "import 'package:flutter/material.dart';\n")

        self.assertEqual(messages(findings), [])

    def test_an_import_that_does_not_start_a_line_is_not_read(self):
        """The anchor is the whole defence against a fully qualified
        name in a comment becoming an edge nobody wrote."""
        findings = self.imports(f"// {CROSSES}  {CROSSES}")

        self.assertEqual(messages(findings), [])


class CheckUnusedRulesTest(RegistryTestCase):
    """A rule the code no longer uses, in its two weights."""

    def unused(self, statement: str = CROSSES, **overrides):
        return self.check_slice(
            sources={"src/notes/note.dart": statement}, **overrides)

    def two_ports(self, statement: str = CROSSES):
        """One via the code goes through, one it does not."""
        return self.unused(statement, may_depend_on=[
            depends("sync", "src/sync/domain/**", "src/sync/sync.dart")])

    def test_a_via_no_import_goes_through(self):
        findings = self.two_ports()

        self.assertEqual(rules(findings), ["unused"])
        self.assertIn("via 'src/sync/sync.dart' is used by no import",
                      messages(findings)[0])

    def test_over_permission_leaves_the_exit_code_alone(self):
        findings = self.two_ports()

        self.assertEqual(checking.errors(findings), ())

    def test_an_edge_no_import_goes_through_is_one_finding(self):
        """The two rules nest: every via unused is the edge unused."""
        findings = self.two_ports("import 'data/notes_table.dart';\n")

        self.assertEqual(rules(findings), ["unused"])
        self.assertIn("no import goes through any of its via",
                      messages(findings)[0])

    def test_one_matching_import_is_use(self):
        """A port is a surface; a slice reaching part of it has not
        drifted."""
        findings = self.unused(
            may_depend_on=[depends("sync", "src/sync/**")])

        self.assertEqual(messages(findings), [])

    def test_a_via_that_names_nothing_is_not_reported_twice(self):
        """`ports` already has it, and one broken line is not two
        findings."""
        findings = self.unused(may_depend_on=[
            depends("sync", "src/sync/domain/**", "src/sync/gone/**")])

        self.assertEqual(rules(findings), ["ports"])

    def test_an_exception_no_import_matches(self):
        findings = self.unused(
            may_depend_on=[depends("sync", "src/sync/domain/**")],
            approved_exceptions=[exception("src/sync/sync.dart")])

        self.assertEqual(rules(findings), ["unused"])
        self.assertIn("matches no import this slice writes",
                      messages(findings)[0])

    def test_a_record_naming_what_is_not_there_refuses_a_commit(self):
        findings = self.unused(
            may_depend_on=[depends("sync", "src/sync/domain/**")],
            approved_exceptions=[exception("src/sync/sync.dart")])

        self.assertEqual(checking.errors(findings), findings)

    def test_an_exception_an_import_matches_is_no_finding(self):
        findings = self.unused(
            "import '../sync/sync.dart';\n",
            approved_exceptions=[exception("src/sync/sync.dart")])

        self.assertEqual(messages(findings), [])


class SeverityTest(unittest.TestCase):
    """What the exit code is computed from, and what a line looks like."""

    def test_a_finding_is_an_error_unless_it_says_otherwise(self):
        self.assertEqual(checking.Finding("a", "r", "m").severity,
                         checking.ERROR)

    def test_an_error_prints_as_it_always_has(self):
        """The hook and every existing fixture read this line."""
        self.assertEqual(str(checking.Finding("a", "r", "m")), "a: m")

    def test_a_notice_says_so_in_the_line(self):
        self.assertEqual(
            str(checking.Finding("a", "r", "m", checking.NOTICE)),
            "a: notice: m")

    def test_only_errors_refuse_a_commit(self):
        notice = checking.Finding("a", "unused", "m", checking.NOTICE)
        error = checking.Finding("b", "imports", "m")

        self.assertEqual(checking.errors((notice, error)), (error,))


# One Dart package, so that `package:` resolution has a pubspec to
# derive its prefix from. The registry above it uses `src`, which is not
# a package root, which is why this one is separate.
PACKAGE_REGISTRIES = {
    "component": {
        "directory": f"{REGISTRY}/",
        "source_roots": ["pkg/lib"],
    },
}

PACKAGE_TRACKED = ("pkg/lib/notes/note.dart", "pkg/lib/sync/sync.dart",
                   "doc/slices/notes/notes.md", "doc/slices/sync/sync.md")

# One Kotlin package, for the import form that names a package rather
# than a class.
KOTLIN_TRACKED = ("src/com/a/RecordKind.kt", "src/notes/note.kt",
                  "doc/slices/notes/notes.md", "doc/slices/sync/sync.md")


class CrossingTest(RegistryTestCase):
    """The scan itself: what counts as an import, and what it names."""

    def crossings(self, sources, present=PRESENT, files=None, **kwargs):
        architecture = self.architecture(files or both_slices(),
                                         sources=sources, present=present,
                                         **kwargs)
        return imports.crossings(architecture, present)

    def test_a_relative_import_resolves_against_its_own_directory(self):
        found = self.crossings({
            "src/notes/data/notes_table.dart":
                "import '../../sync/domain/record_kind.dart';\n"})

        self.assertEqual([(one.source, one.target, one.imported)
                          for one in found],
                         [("notes", "sync",
                           "src/sync/domain/record_kind.dart")])

    def test_a_crossing_carries_what_was_written_and_where(self):
        found = self.crossings({"src/notes/note.dart": f"\n{CROSSES}"})

        self.assertEqual(found[0].written,
                         "../sync/domain/record_kind.dart")
        self.assertEqual(found[0].location, "src/notes/note.dart:2")

    def test_a_test_file_is_not_read(self):
        """`may_depend_on` governs the source roots; the schema says
        why."""
        found = self.crossings({"test/notes/note_test.dart": CROSSES})

        self.assertEqual(found, ())

    def test_a_package_import_resolves_through_the_pubspec_beside_lib(self):
        """The prefix is derived: a source root called `lib` with a
        pubspec beside it is a package, and the pubspec names it."""
        found = self.crossings(
            {"pkg/pubspec.yaml": "name: fixture\n",
             "pkg/lib/notes/note.dart":
                 "import 'package:fixture/sync/sync.dart';\n"},
            present=PACKAGE_TRACKED, files=self.package_registry(),
            registries=PACKAGE_REGISTRIES)

        self.assertEqual([one.imported for one in found],
                         ["pkg/lib/sync/sync.dart"])

    def test_a_lib_root_with_no_pubspec_is_not_guessed_at(self):
        found = self.crossings(
            {"pkg/lib/notes/note.dart":
                 "import 'package:fixture/sync/sync.dart';\n"},
            present=PACKAGE_TRACKED, files=self.package_registry(),
            registries=PACKAGE_REGISTRIES)

        self.assertEqual(found, ())

    def test_a_kotlin_import_names_the_file_declaring_the_class(self):
        found = self.crossings({"src/notes/note.kt":
                                "import com.a.RecordKind\n"},
                               present=KOTLIN_TRACKED,
                               files=self.kotlin_registry())

        self.assertEqual([one.imported for one in found],
                         ["src/com/a/RecordKind.kt"])

    def test_a_kotlin_wildcard_import_names_the_package(self):
        """Legal Kotlin this repository writes none of; reading it is
        what keeps it from being a silent miss."""
        found = self.crossings({"src/notes/note.kt": "import com.a.*\n"},
                               present=KOTLIN_TRACKED,
                               files=self.kotlin_registry())

        self.assertEqual([one.imported for one in found],
                         ["src/com/a/RecordKind.kt"])

    def package_registry(self) -> dict[str, str]:
        return {f"{REGISTRY}/notes/meta.yml": meta(
                    NOTES, owns=["pkg/lib/notes/**"]),
                f"{REGISTRY}/sync/meta.yml": meta(
                    SYNC, owns=["pkg/lib/sync/**"])}

    def kotlin_registry(self) -> dict[str, str]:
        return {f"{REGISTRY}/notes/meta.yml": meta(NOTES),
                f"{REGISTRY}/sync/meta.yml": meta(
                    SYNC, owns=["src/com/a/**"])}


# One Cargo workspace of two crates, one slice each. The workspace root
# sits above the source root, where nothing owns it, which is where a
# repository keeping its crates under one directory puts it.
RUST_REGISTRIES = {
    "component": {
        "directory": f"{REGISTRY}/",
        "source_roots": ["core/crates"],
    },
}

APP = {
    "id": "app",
    "title": "The facade a shell sees",
    "owns": ["core/crates/app/**"],
    "may_depend_on": [],
    "approved_exceptions": [],
    "doc": ["doc/slices/app/app.md"],
}

CRYPTO = {
    "id": "crypto",
    "title": "Keys and seals",
    "owns": ["core/crates/crypto/**"],
    "may_depend_on": [],
    "approved_exceptions": [],
    "doc": ["doc/slices/crypto/crypto.md"],
}

APP_MANIFEST = "core/crates/app/Cargo.toml"
CRYPTO_MANIFEST = "core/crates/crypto/Cargo.toml"
CRYPTO_ROOT = "core/crates/crypto/src/lib.rs"

WORKSPACE = """\
[workspace]
members = ["crates/*"]

[workspace.dependencies]
crypto = { path = "crates/crypto" }
serde = "1.0"
"""

# What `app` writes when it reaches `crypto`: the line a crossing sits
# at is the second.
DEPENDS_ON_CRYPTO = "[dependencies]\ncrypto = { workspace = true }\n"

NO_DEPENDENCIES = '[package]\nname = "app"\n'

RUST_SOURCES = {
    "core/Cargo.toml": WORKSPACE,
    CRYPTO_MANIFEST: '[package]\nname = "crypto"\n',
    CRYPTO_ROOT: "pub fn seal() {}\n",
    "core/crates/app/src/lib.rs": "pub fn open() {}\n",
}

RUST_TRACKED = (*RUST_SOURCES, APP_MANIFEST,
                "doc/slices/app/app.md", "doc/slices/crypto/crypto.md")


def rust_slices(**overrides) -> dict[str, str]:
    """The two-crate registry, with one field of `app` changed."""
    return {f"{REGISTRY}/app/meta.yml": meta(APP, **overrides),
            f"{REGISTRY}/crypto/meta.yml": meta(CRYPTO)}


# A workspace between `app` and `core`'s, mapping `crypto` to a crate
# nobody wrote: `app` reaches `crypto` only if this one passes it over.
INNER = "core/crates/Cargo.toml"


def inner_workspace(config: str) -> str:
    """The inner workspace's manifest, with ``config`` under it."""
    return (f"[workspace]\n{config}\n\n[workspace.dependencies]\n"
            'crypto = { path = "elsewhere" }\n')


class CargoCrossingTest(RegistryTestCase):
    """A Rust crossing: a manifest's dependency on another slice's crate,
    reaching the file a Rust `via` names."""

    def crossings(self, manifest: str, extra=None, present=RUST_TRACKED,
                  files=None, registries=RUST_REGISTRIES):
        sources = {**RUST_SOURCES, APP_MANIFEST: manifest, **(extra or {})}
        architecture = self.architecture(
            files or rust_slices(), registries=registries, sources=sources,
            present=present)
        return imports.crossings(architecture, present)

    def reached(self, manifest: str, **kwargs) -> list[str]:
        return [one.imported for one in self.crossings(manifest, **kwargs)]

    def test_a_path_dependency_reaches_the_crate_root_of_another_slice(
            self):
        found = self.crossings(
            '[dependencies]\ncrypto = { path = "../crypto" }\n')

        self.assertEqual([(one.source, one.target, one.imported)
                          for one in found],
                         [("app", "crypto", CRYPTO_ROOT)])

    def test_workspace_true_resolves_through_a_root_outside_the_sources(
            self):
        """`core/Cargo.toml` is under no source root, and its
        `[workspace.dependencies]` path is relative to itself."""
        self.assertEqual(self.reached(DEPENDS_ON_CRYPTO), [CRYPTO_ROOT])

    def test_a_lib_path_names_the_crate_root_in_place_of_src_lib_rs(self):
        root = "core/crates/crypto/src/crypto.rs"
        reached = self.reached(
            DEPENDS_ON_CRYPTO,
            extra={CRYPTO_MANIFEST: '[package]\nname = "crypto"\n\n'
                                    '[lib]\npath = "src/crypto.rs"\n',
                   root: "pub fn seal() {}\n"},
            present=(*RUST_TRACKED, root))

        self.assertEqual(reached, [root])

    def test_a_target_specific_dependency_is_read(self):
        reached = self.reached(
            "[target.'cfg(not(target_family = \"wasm\"))'.dependencies]\n"
            "crypto = { workspace = true }\n")

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_a_build_dependency_is_read(self):
        reached = self.reached(
            "[build-dependencies]\ncrypto = { workspace = true }\n")

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_an_optional_dependency_is_read(self):
        reached = self.reached(
            "[dependencies]\n"
            "crypto = { workspace = true, optional = true }\n")

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_a_dev_dependency_is_not_read_plain_or_per_target(self):
        """A test constructs what it exercises; the schema exempts the
        test roots for the same reason."""
        found = self.crossings(
            "[dev-dependencies]\ncrypto = { workspace = true }\n\n"
            "[target.'cfg(unix)'.dev-dependencies]\n"
            'crypto = { path = "../crypto" }\n')

        self.assertEqual(found, ())

    def test_a_version_or_git_dependency_is_no_crossing(self):
        """Neither names a crate this repository holds, even when a
        crate of the same name is in the workspace."""
        found = self.crossings(
            '[dependencies]\ncrypto = "1.0"\n\n'
            "[build-dependencies]\n"
            'crypto = { git = "https://example.com/crypto.git" }\n')

        self.assertEqual(found, ())

    def test_a_dependency_on_a_crate_its_own_slice_owns_is_no_crossing(
            self):
        found = self.crossings(
            '[dependencies]\nmacros = { path = "macros" }\n',
            extra={"core/crates/app/macros/Cargo.toml":
                       '[package]\nname = "macros"\n',
                   "core/crates/app/macros/src/lib.rs": "\n"},
            present=(*RUST_TRACKED, "core/crates/app/macros/Cargo.toml",
                     "core/crates/app/macros/src/lib.rs"))

        self.assertEqual(found, ())

    def test_a_crossing_sits_at_the_line_naming_it_in_its_counted_table(
            self):
        """The `[dev-dependencies]` above names the same crate first,
        and is not where the edge is written."""
        found = self.crossings(
            "[dev-dependencies]\ncrypto = { workspace = true }\n\n"
            "[dependencies]\nserde = { workspace = true }\n"
            "crypto = { workspace = true }\n")

        self.assertEqual([(one.location, one.written) for one in found],
                         [(f"{APP_MANIFEST}:6", "crypto")])

    def test_one_crate_in_two_counted_tables_is_two_crossings_in_line_order(
            self):
        """Two lines write it, the way two import lines would."""
        found = self.crossings(
            "[build-dependencies]\ncrypto = { workspace = true }\n\n"
            f"{DEPENDS_ON_CRYPTO}")

        self.assertEqual([one.location for one in found],
                         [f"{APP_MANIFEST}:2", f"{APP_MANIFEST}:5"])

    def test_a_crate_under_a_test_root_is_no_crossing(self):
        """`may_depend_on` governs the source roots, so a crate root
        outside them is not one, as a Dart import into one is not."""
        fake = "core/testing/fake"
        found = self.crossings(
            '[dependencies]\nfake = { path = "../../testing/fake" }\n',
            extra={f"{fake}/Cargo.toml": '[package]\nname = "fake"\n',
                   f"{fake}/src/lib.rs": "\n"},
            present=(*RUST_TRACKED, f"{fake}/Cargo.toml",
                     f"{fake}/src/lib.rs"),
            files={f"{REGISTRY}/app/meta.yml": meta(APP),
                   f"{REGISTRY}/crypto/meta.yml": meta(
                       CRYPTO, owns=["core/crates/crypto/**",
                                     "core/testing/**"])},
            registries={"component": {
                **RUST_REGISTRIES["component"],
                "test_roots": ["core/testing"]}})

        self.assertEqual(found, ())

    def test_a_manifest_that_will_not_parse_is_skipped_and_the_rest_read(
            self):
        """The broken manifest sorts first, so a scan that stopped at it
        would read nothing after."""
        bench = "core/crates/app/bench/Cargo.toml"
        found = self.crossings(
            "[dependencies\ncrypto = \n",
            extra={bench: '[dependencies]\n'
                          'crypto = { path = "../../crypto" }\n'},
            present=(*RUST_TRACKED, bench))

        self.assertEqual([one.path for one in found], [bench])

    def test_a_use_line_with_no_manifest_dependency_is_no_crossing(self):
        """No `.rs` file is opened: what the manifest does not name does
        not compile."""
        found = self.crossings(
            NO_DEPENDENCIES,
            extra={"core/crates/app/src/lib.rs": "use crypto::seal;\n"})

        self.assertEqual(found, ())

    def test_a_workspace_root_the_tree_does_not_list_resolves_nothing(
            self):
        """Only what git listed is read, which is also what keeps the
        search for a root inside the repository."""
        present = tuple(path for path in RUST_TRACKED
                        if path != "core/Cargo.toml")

        self.assertEqual(self.crossings(DEPENDS_ON_CRYPTO, present=present),
                         ())

    def test_package_workspace_names_a_root_that_is_not_an_ancestor(self):
        """The ancestor declares no such dependency here, so only the
        root `package.workspace` names can resolve it."""
        reached = self.reached(
            '[package]\nname = "app"\nworkspace = "../../../ws"\n\n'
            f"{DEPENDS_ON_CRYPTO}",
            extra={"core/Cargo.toml": "[workspace]\n",
                   "ws/Cargo.toml": "[workspace]\n\n"
                                    "[workspace.dependencies]\n"
                                    'crypto = { path = '
                                    '"../core/crates/crypto" }\n'},
            present=(*RUST_TRACKED, "ws/Cargo.toml"))

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_a_manifest_declaring_a_workspace_is_its_own_root(self):
        """The ancestor declares no such dependency, so only the
        member's own `[workspace]` can resolve it."""
        reached = self.reached(
            '[package]\nname = "app"\n\n[workspace]\n\n'
            "[workspace.dependencies]\n"
            'crypto = { path = "../crypto" }\n\n'
            f"{DEPENDS_ON_CRYPTO}",
            extra={"core/Cargo.toml": "[workspace]\n"})

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_a_workspace_excluding_the_member_is_not_its_root(self):
        """Cargo passes it over and, finding no other, refuses the
        tree: no crossing, the way any root it cannot find is none."""
        found = self.crossings(
            DEPENDS_ON_CRYPTO,
            extra={"core/Cargo.toml":
                   WORKSPACE.replace("members = [\"crates/*\"]\n",
                                     'members = ["crates/*"]\n'
                                     'exclude = ["crates/app"]\n')})

        self.assertEqual(found, ())

    def test_an_excluded_member_resolves_through_the_next_root_up(self):
        """`core/crates` excludes `app` and maps `crypto` nowhere it
        could reach; `core`, the next root up, is the one Cargo takes."""
        inner = "core/crates/Cargo.toml"
        reached = self.reached(
            DEPENDS_ON_CRYPTO,
            extra={inner: '[workspace]\nexclude = ["app"]\n\n'
                          "[workspace.dependencies]\n"
                          'crypto = { path = "elsewhere" }\n'},
            present=(*RUST_TRACKED, inner))

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_a_member_named_explicitly_overrides_an_exclude_above_it(
            self):
        """Cargo's `is_excluded`: an explicit `members` entry wins over
        an `exclude` covering the same directory."""
        reached = self.reached(
            DEPENDS_ON_CRYPTO,
            extra={"core/Cargo.toml":
                   WORKSPACE.replace("members = [\"crates/*\"]\n",
                                     'members = ["crates/app"]\n'
                                     'exclude = ["crates"]\n')})

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_an_exclude_keeps_out_every_crate_under_it_whatever_the_glob(
            self):
        """`crates/*` is compared as written, so it names no directory
        and does not bring `crates/app` back."""
        found = self.crossings(
            DEPENDS_ON_CRYPTO,
            extra={"core/Cargo.toml":
                   WORKSPACE.replace("members = [\"crates/*\"]\n",
                                     'members = ["crates/*"]\n'
                                     'exclude = ["crates"]\n')})

        self.assertEqual(found, ())

    def test_an_exclude_is_a_directory_and_not_a_prefix(self):
        """`crates/ap` is not above `crates/app`."""
        reached = self.reached(
            DEPENDS_ON_CRYPTO,
            extra={"core/Cargo.toml":
                   WORKSPACE.replace("members = [\"crates/*\"]\n",
                                     'members = ["crates/*"]\n'
                                     'exclude = ["crates/ap"]\n')})

        self.assertEqual(reached, [CRYPTO_ROOT])

    def past_inner(self, config: str) -> list[str]:
        """What `app` reaches under an inner workspace with ``config``.

        `core/crates` maps `crypto` nowhere, so `crypto`'s root is
        reached only when that workspace excludes `app` and the search
        goes on to `core`.
        """
        return self.reached(DEPENDS_ON_CRYPTO,
                            extra={INNER: inner_workspace(config)},
                            present=(*RUST_TRACKED, INNER))

    def test_an_exclude_naming_the_members_manifest_excludes_it(self):
        """Cargo tests the path of the member's `Cargo.toml`, not of its
        directory."""
        reached = self.past_inner('exclude = ["app/Cargo.toml"]')

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_a_dot_and_a_trailing_slash_in_an_exclude_name_nothing(self):
        """Neither is a path component, so `./app/` is `app`."""
        reached = self.past_inner('exclude = ["./app/"]')

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_a_member_entry_through_dot_dot_does_not_name_the_member(self):
        """Cargo keeps `..` as written: `app/../app` is not above
        `app/Cargo.toml`, so the exclude stands."""
        reached = self.past_inner(
            'members = ["app/../app"]\nexclude = ["app"]')

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_an_absolute_exclude_names_the_resolved_directory_it_spells(
            self):
        """Joined to the root, an absolute entry stands for itself, and
        Cargo holds the member's path resolved: the repository is read
        here through a link, and the entry spells where it leads."""
        present = (*RUST_TRACKED, INNER)
        written = self.architecture(
            rust_slices(), registries=RUST_REGISTRIES,
            sources={**RUST_SOURCES, APP_MANIFEST: DEPENDS_ON_CRYPTO})
        link = Path(tempfile.mkdtemp()) / "repository"
        self.addCleanup(shutil.rmtree, link.parent, ignore_errors=True)
        link.symlink_to(written.root.resolve())
        app = written.root.resolve() / "core/crates/app"
        (link / INNER).write_text(inner_workspace(f'exclude = ["{app}"]'),
                                  encoding="utf-8")
        architecture = load_architecture(Configuration.defaults(link),
                                         present)

        reached = [one.imported
                   for one in imports.crossings(architecture, present)]

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_a_target_specific_build_dependency_is_read(self):
        reached = self.reached(
            "[target.'cfg(unix)'.build-dependencies]\n"
            "crypto = { workspace = true }\n")

        self.assertEqual(reached, [CRYPTO_ROOT])

    def test_a_dependency_written_as_its_own_table_sits_at_its_header(
            self):
        """`[dependencies.crypto]` names the crate on the header line,
        and no key line below it does."""
        found = self.crossings(
            f"{NO_DEPENDENCIES}\n[dependencies.crypto]\nworkspace = true\n")

        self.assertEqual([one.location for one in found],
                         [f"{APP_MANIFEST}:4"])

    def test_a_table_written_inline_sits_at_the_line_naming_the_table(
            self):
        """No line names `crypto` on its own; the line opening the
        inline table that holds it is where it is written."""
        found = self.crossings(
            f"{NO_DEPENDENCIES}\n[target.'cfg(unix)']\n"
            "dependencies = { crypto = { workspace = true } }\n")

        self.assertEqual([one.location for one in found],
                         [f"{APP_MANIFEST}:5"])

    def test_a_dotted_key_over_several_lines_sits_at_its_first(self):
        found = self.crossings(
            "[dependencies]\ncrypto.workspace = true\n"
            "crypto.optional = true\n")

        self.assertEqual([one.location for one in found],
                         [f"{APP_MANIFEST}:2"])

    def test_a_line_that_is_neither_a_header_nor_a_key_is_read_past(self):
        """A nested array's line opens with `[` and holds an `=`, and
        reads as TOML neither as a header nor as a key."""
        found = self.crossings(
            f"{NO_DEPENDENCIES}\n[package.metadata.matrix]\npairs = [\n"
            '  ["a=b", "c"],\n]\n\n'
            f"{DEPENDS_ON_CRYPTO}")

        self.assertEqual([one.location for one in found],
                         [f"{APP_MANIFEST}:10"])


class CargoCheckTest(RegistryTestCase):
    """A Cargo crossing, judged by the rules an import is."""

    def check_manifest(self, manifest: str = DEPENDS_ON_CRYPTO,
                       **overrides):
        return self.check(rust_slices(**overrides), RUST_TRACKED,
                          registries=RUST_REGISTRIES,
                          sources={**RUST_SOURCES, APP_MANIFEST: manifest})

    def test_an_edge_whose_via_is_the_crate_root_is_used(self):
        findings = self.check_manifest(
            may_depend_on=[depends("crypto", CRYPTO_ROOT)])

        self.assertEqual(messages(findings), [])

    def test_a_via_covering_the_whole_crate_is_used_too(self):
        findings = self.check_manifest(
            may_depend_on=[depends("crypto", "core/crates/crypto/**")])

        self.assertEqual(messages(findings), [])

    def test_an_undeclared_slice_s_crate_is_an_imports_error_at_its_line(
            self):
        findings = self.check_manifest(f"{NO_DEPENDENCIES}\n"
                                       f"{DEPENDS_ON_CRYPTO}")

        self.assertEqual([(one.path, one.rule) for one in findings],
                         [(f"{APP_MANIFEST}:5", "imports")])
        self.assertIn(f"imports {CRYPTO_ROOT}, and 'app' → 'crypto' is an "
                      f"edge the registry does not declare",
                      messages(findings)[0])

    def test_a_dependency_on_an_undeclared_slice_refuses_a_commit(self):
        findings = self.check_manifest()

        self.assertEqual(len(findings), 1)
        self.assertEqual(checking.errors(findings), findings)

    def test_a_declared_edge_no_manifest_uses_is_still_an_unused_notice(
            self):
        findings = self.check_manifest(
            NO_DEPENDENCIES, may_depend_on=[depends("crypto", CRYPTO_ROOT)])

        self.assertEqual([(one.rule, one.severity) for one in findings],
                         [("unused", checking.NOTICE)])
        self.assertIn("no import goes through any of its via",
                      messages(findings)[0])

    def test_an_exception_from_the_manifest_covers_its_dependency(self):
        """Nothing new is needed: the crate root is a path, and `from`
        names the manifest that writes it."""
        findings = self.check_manifest(approved_exceptions=[exception(
            CRYPTO_ROOT, **{"from": APP_MANIFEST})])

        self.assertEqual(messages(findings), [])


class CheckChildRulesTest(RegistryTestCase):

    def child(self, sources=None, **overrides):
        return self.check({
            f"{REGISTRY}/notes/meta.yml": meta(NOTES),
            f"{REGISTRY}/sync/meta.yml": meta(SYNC),
            f"{REGISTRY}/notes/editor/meta.yml": meta(
                NOTES, id="editor", owns=["src/notes/editor/**"],
                doc=["doc/slices/notes/editor/editor.md"], **overrides),
        }, sources=sources)

    def test_a_child_reaching_what_its_parent_may_not(self):
        findings = self.child(
            may_depend_on=[depends("sync", "src/sync/domain/**")])

        self.assertIn("children", rules(findings))
        self.assertIn("its parent 'notes' may not depend on",
                      " ".join(messages(findings)))

    def test_a_child_may_depend_on_the_parent_it_sits_inside(self):
        findings = self.child(
            sources={"src/notes/editor/editor.dart":
                     "import '../note.dart';\n"},
            may_depend_on=[depends("notes", "src/notes/note.dart")])

        self.assertEqual(messages(findings), [])


class CheckDocRulesTest(RegistryTestCase):

    def test_a_doc_path_the_working_tree_has_not_got(self):
        findings = self.check_slice(
            doc=["doc/slices/notes/notes.md", "doc/moved.md"])

        self.assertEqual(rules(findings), ["docs"])
        self.assertIn("is not a file in the working tree",
                      messages(findings)[0])

    def test_without_a_present_list_the_joins_say_nothing(self):
        findings = self.check_slice(present=(),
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
            present=(*PRESENT, path))
        return architecture.traps

    def trap_findings(self, body: str, path: str = TRAP_PAGE):
        return self.check({**both_slices(), path: self.page(body)},
                          present=(*PRESENT, path))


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
        # file in the tree naming one is a `task check` finding.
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

    def test_a_glob_that_matches_no_file_in_the_working_tree(self):
        findings = self.trap_findings(GONE)

        self.assertIn("matches no file in the working tree",
                      messages(findings)[0])

    def test_a_block_with_no_heading_above_it(self):
        findings = self.check(
            {**both_slices(), TRAP_PAGE: WELL_FORMED_BLOCK},
            present=(*PRESENT, TRAP_PAGE))

        self.assertIn("no heading above the block", messages(findings)[0])

    def test_a_block_in_a_file_no_root_covers(self):
        findings = self.trap_findings(WELL_FORMED, "src/notes/theming.md")

        self.assertEqual(rules(findings), ["traps"])
        self.assertIn("surfaced by nothing", messages(findings)[0])

    def test_a_finding_names_the_file_and_the_line(self):
        findings = self.trap_findings(GONE)

        self.assertEqual(findings[0].path, f"{TRAP_PAGE}:5")


class GitTreeTestCase(unittest.TestCase):
    """A temporary repository, and the command driven inside it."""

    def start(self, files: dict[str, str],
              registries: dict | None = None) -> None:
        self.root = write_registry(files, registries)
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / ".cairn").mkdir()
        (self.root / ".cairn" / "cairn.yml").write_text(
            "# the defaults, which is this registry's layout\n",
            encoding="utf-8")
        self.git("init", "--quiet")

    def git(self, *arguments: str) -> None:
        subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=Test",
             "-c", "user.email=test@example.com", *arguments],
            capture_output=True, text=True, check=True,
        )

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "the registry as it was")

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_command(self, *argv: str) -> tuple[int, str]:
        out, err = StringIO(), StringIO()
        here = os.getcwd()
        os.chdir(self.root)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, out.getvalue()

    def check(self) -> tuple[int, str]:
        return self.run_command("arch", "check")


class WorkingTreeCheckTest(GitTreeTestCase):
    """``arch check`` against a tree, not against a handed-in list.

    Every case above passes ``present`` as a literal, which can say
    nothing about what git answers. These build a repository, write into
    it, and drive the command, because what is claimed is the join.
    """

    def setUp(self):
        self.start(both_slices())
        for name in ("doc/slices/notes/notes.md",
                     "doc/slices/sync/sync.md"):
            self.write(name, "# A slice\n")
        for name in ("src/notes/note.dart", "src/sync/sync.dart"):
            self.write(name, "// nothing imported\n")

    def test_the_registry_as_committed_is_no_finding(self):
        self.commit()

        code, output = self.check()

        self.assertEqual(code, EXIT_OK, output)

    def test_a_source_written_this_session_needs_a_slice_to_own_it(self):
        self.commit()
        self.write("src/loose/thing.dart", "// owned by nobody\n")

        code, output = self.check()

        self.assertEqual(code, EXIT_FINDINGS, output)
        self.assertIn("no slice of the component registry owns this path",
                      output)

    def test_a_trap_in_a_page_written_this_session_is_read_and_checked(
            self):
        self.commit()
        self.write(TRAP_PAGE, GONE)

        code, output = self.check()

        self.assertEqual(code, EXIT_FINDINGS, output)
        self.assertIn("matches no file in the working tree", output)

    def test_an_import_into_an_ignored_directory_is_not_a_crossing(self):
        self.write(".gitignore", "src/_gen/\n")
        self.write("src/_gen/thing.dart", "// rebuilt, never kept\n")
        self.write("src/notes/note.dart",
                   "import '../_gen/thing.dart';\n")
        self.commit()

        code, output = self.check()

        self.assertEqual(code, EXIT_OK, output)

    def test_the_same_generated_tree_unignored_is_a_path_nobody_owns(self):
        self.write("src/_gen/thing.dart", "// rebuilt, never kept\n")
        self.write("src/notes/note.dart",
                   "import '../_gen/thing.dart';\n")
        self.commit()

        code, output = self.check()

        self.assertEqual(code, EXIT_FINDINGS, output)
        self.assertIn("src/_gen/thing.dart", output)


class CargoWorkingTreeTest(GitTreeTestCase):
    """Both commands over a Cargo workspace git lists, whose root sits
    above the source root."""

    def setUp(self):
        self.start(rust_slices(
            may_depend_on=[depends("crypto", CRYPTO_ROOT)]),
            RUST_REGISTRIES)
        for name, text in RUST_SOURCES.items():
            self.write(name, text)
        self.write(APP_MANIFEST, DEPENDS_ON_CRYPTO)
        for name in ("doc/slices/app/app.md",
                     "doc/slices/crypto/crypto.md"):
            self.write(name, "# A slice\n")
        self.commit()

    def test_manifests_the_registry_permits_are_no_finding(self):
        code, output = self.check()

        self.assertEqual((code, output), (EXIT_OK, "no findings\n"))

    def test_a_manifest_naming_a_slice_it_has_no_edge_to_refuses(self):
        self.write(CRYPTO_MANIFEST, '[package]\nname = "crypto"\n\n'
                                    '[dependencies]\n'
                                    'app = { path = "../app" }\n')

        code, output = self.check()

        self.assertEqual(code, EXIT_FINDINGS, output)
        self.assertIn(f"{CRYPTO_MANIFEST}:5: imports "
                      f"core/crates/app/src/lib.rs", output)

    def test_usage_lists_the_manifest_under_the_via_it_went_through(self):
        code, output = self.run_command("arch", "usage")
        lines = output.splitlines()
        via = next(number for number, line in enumerate(lines)
                   if line.startswith(f"    {CRYPTO_ROOT} "))

        self.assertEqual(code, EXIT_OK)
        self.assertEqual(lines[via].split()[-1], "1")
        self.assertEqual(lines[via + 1], f"      {APP_MANIFEST}")


class CommandTest(unittest.TestCase):
    """The command, driven through the top-level parser.

    It reads this repository, which is the registry it is about; it takes
    no directory, for the same reason ``adr check`` takes no corpus.
    """

    def run_command(self, *argv) -> tuple[int, str]:
        out, err = StringIO(), StringIO()
        here = os.getcwd()
        os.chdir(PROJECT)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = main(list(argv))
        finally:
            os.chdir(here)
        return code, out.getvalue()

    def test_check_over_the_fixture_project_finds_nothing(self):
        code, output = self.run_command("arch", "check")

        self.assertEqual(code, EXIT_OK)
        self.assertIn("no findings", output)

    def test_check_json_parses(self):
        _, output = self.run_command("arch", "check", "--json")

        self.assertEqual(json.loads(output)["findings"], [])

    def test_a_finding_is_an_answer_not_a_failure(self):
        self.assertEqual(EXIT_FINDINGS, 2)

    def test_usage_over_this_repository_counts_every_port(self):
        code, output = self.run_command("arch", "usage")

        self.assertEqual(code, EXIT_OK)
        self.assertIn("nothing unused", output)

    def test_usage_json_carries_the_same_answer(self):
        _, output = self.run_command("arch", "usage", "--json")
        totals = json.loads(output)["totals"]

        self.assertEqual(totals["unused"], 0)
        self.assertGreater(totals["imports"], 0)


class TheFixtureProjectTest(unittest.TestCase):
    """The rules run over a whole registry rather than over one slice.

    Every test above builds the registry it is about. These read the
    fixture project entire, which is the only thing here that can fail
    the way a real registry fails: a root that is not there, a port
    naming nothing, an import crossing a boundary no via covers.

    A project's own registries are guarded by its own pre-commit hook
    running ``cairn arch check``. That is where "the hook misses
    --no-verify" belongs, and it is not this repository.
    """

    def setUp(self):
        self.present = tuple(path.as_posix()
                             for path in present_files(HERE.root))
        self.architecture = load_architecture(HERE, self.present)

    def test_both_registries_describe_what_is_there(self):
        findings = checking.check(self.architecture, self.present)

        self.assertEqual([str(finding) for finding in findings], [])

    def test_every_declared_root_is_a_path_this_repository_holds(self):
        """A root nothing matches would make coverage vacuously true."""
        for registry in self.architecture.registries:
            for root in registry.roots:
                with self.subTest(root=root):
                    self.assertTrue(
                        any(path.startswith(f"{root}/")
                            for path in self.present),
                        f"{root} holds no file of this repository's")

    def test_every_slice_carries_both_halves(self):
        self.assertEqual(len(self.architecture.slices), 2)
        for entry in self.architecture.slices:
            with self.subTest(slice=entry.path):
                page = f"{entry.directory}/{entry.id}.md"
                self.assertIn(page, self.present)
                self.assertEqual(entry.doc[0], page)

    def test_every_trap_this_repository_holds_binds_a_path_that_is_there(self):
        """Empty until D012 re-files them, and not vacuous even then.

        A trap binding a path that moved is a trap nobody is shown
        again, which is the one failure the binding exists to prevent.
        """
        for trap in self.architecture.traps:
            for glob in trap.binds:
                with self.subTest(trap=trap.location, glob=glob):
                    self.assertTrue(
                        any(matches(glob, path)
                            for path in self.present),
                        f"{trap.location}: binds '{glob}', which "
                        f"matches no file that is there")

    def test_every_scanned_root_is_a_directory_this_repository_holds(self):
        """A root nothing matches would make the placement rule
        vacuous."""
        for root in self.architecture.trap_format.roots:
            with self.subTest(root=root):
                self.assertTrue(
                    any(path.startswith(f"{root}/")
                        for path in self.present),
                    f"{root} holds no file of this repository's")

    def test_the_import_scan_reads_what_this_repository_writes(self):
        """A scan that found nothing would make both new rule groups
        vacuous, and every check over them silent."""
        found = imports.crossings(self.architecture, self.present)

        self.assertGreater(len(found), 0)
        self.assertEqual({one.registry for one in found}, {"app"})

    def test_no_declared_port_is_over_permission(self):
        """A notice leaves the exit code alone, so nothing else here
        would fail if one appeared."""
        findings = checking.check(self.architecture, self.present)

        self.assertEqual([str(one) for one in findings
                          if one.severity == checking.NOTICE], [])

    def test_every_declared_port_names_something_that_exists(self):
        """What the unused rules skip, so that skipping it is not how a
        broken port goes unnoticed: `ports` is what reports these."""
        for entry in self.architecture.slices:
            surface = ports.surface(self.architecture, entry,
                                    frozenset(self.present))
            with self.subTest(slice=entry.path):
                self.assertEqual(len(surface.resolvable),
                                 len(surface.named))

    def test_the_exception_count_is_the_number_that_only_shrinks(self):
        """Two, both on the client, both reaching into a data/ layer.

        This is a ratchet rather than a fact: raising it is a decision,
        and the test is where that decision has to be made deliberately.
        """
        exceptions = [(entry.registry, entry.id, one.imported)
                      for entry in self.architecture.slices
                      for one in entry.approved_exceptions]

        self.assertEqual(len(exceptions), 1, exceptions)


if __name__ == "__main__":
    unittest.main()
