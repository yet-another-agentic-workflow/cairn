"""Tests for the adr group: the matcher, the loader, the rules.

Fixtures are written into a temporary corpus that copies this
repository's real ``schema.yml`` and ``doc/areas.yml``. The vocabulary a
rule is checked against is therefore the one that ships, and a fixture
only has to break the one rule it is about.

The backstops at the bottom run over this repository itself, for the
same reason ``test_task.py`` carries one: the pre-commit hook misses a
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
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.adr import auditing, checking  # noqa: E402
from cairn_lib.adr.auditing import (  # noqa: E402
    load_ledger,
    record_hash,
)
from cairn_lib.adr.claims import rests_on  # noqa: E402
from cairn_lib.adr.cli import EXIT_FINDINGS  # noqa: E402
from cairn_lib.adr.errors import AdrError  # noqa: E402
from cairn_lib.adr.globs import matches, overlaps  # noqa: E402
from cairn_lib.adr.graph import graph_of  # noqa: E402
from cairn_lib.adr.listing import index_table, record_lines  # noqa: E402
from cairn_lib.adr.loading import load_corpus  # noqa: E402
from cairn_lib.adr.model import Reference  # noqa: E402
from cairn_lib.cli import main  # noqa: E402
from cairn_lib.configuration import (  # noqa: E402
    Configuration,
    for_directory,
)
from cairn_lib.documents import render  # noqa: E402
from cairn_lib.exits import EXIT_ERROR, EXIT_OK  # noqa: E402
from cairn_lib.provider import TaskLink  # noqa: E402
from cairn_lib.repository import present_files  # noqa: E402

# The fixture project this suite is run against: a corpus, a
# vocabulary, two records and a principle, small enough to read in one
# sitting. cairn ships without a project of its own, and a suite that
# read whichever repository it happened to sit in would assert about
# somebody else's records.
PROJECT = Path(__file__).resolve().parent / "project"
HERE = for_directory(PROJECT)

SCHEMA = HERE.adr_schema
AREAS = HERE.areas

DECISIONS = "doc/adr"
PRINCIPLES = "doc/principles"

# Paths a fixture's ``binds`` and ``detail`` are matched against, so
# that a corpus without a git repository under it can still be asked
# the ``paths`` rules.
PRESENT = ("doc/architecture.md", "doc/security.md",
           "frontend/lib/notes/notes_screen.dart")

DROP = object()

DEFAULT_FIELDS = {
    "id": "ADR-0001",
    "kind": "decision",
    "title": "A decision",
    "area": "system",
    "status": "accepted",
    "built": "full",
    "decided": "2026-01-01",
    "rationale": [{"id": "r1", "kind": "logical",
                   "claim": "Because it follows."}],
    "alternatives": [],
    "binds": ["doc/**"],
}


def record_text(derived: bool = True, body: str = "Prose.",
                **overrides) -> str:
    """One record file, with every field overridable and droppable."""
    fields = {name: value
              for name, value in {**DEFAULT_FIELDS, **overrides}.items()
              if value is not DROP}
    dumped = render(fields)
    if derived:
        dumped = _with_comment(dumped, str(fields.get("id", "")))
    return f"---\n{dumped}---\n\n# {fields.get('title', '')}\n\n{body}\n"


def _with_comment(dumped: str, identifier: str) -> str:
    """The derived-edges comment, where a record carries it."""
    comment = ("# Reverse edges are derived, never written:\n"
               f"#   bin/cairn adr graph {identifier}\n")
    lines = dumped.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if line.startswith("binds:"):
            return "".join(lines[:index]) + comment + "".join(
                lines[index:])
    return dumped + comment


def write_corpus(files: dict[str, str]) -> Path:
    """A temporary corpus carrying this repository's own vocabulary."""
    root = Path(tempfile.mkdtemp())
    (root / DECISIONS).mkdir(parents=True)
    (root / PRINCIPLES).mkdir(parents=True)
    shutil.copy(SCHEMA, root / DECISIONS / "schema.yml")
    shutil.copy(AREAS, root / "doc" / "areas.yml")
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


def messages(findings) -> list[str]:
    return [finding.message for finding in findings]


def rules(findings) -> list[str]:
    return [finding.rule for finding in findings]


class CorpusTestCase(unittest.TestCase):
    """A temporary corpus, thrown away after each test."""

    def corpus(self, files: dict[str, str]):
        root = write_corpus(files)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        return load_corpus(Configuration.defaults(root))

    def check(self, files: dict[str, str], present=PRESENT):
        return checking.check(self.corpus(files), present)


class SegmentMatchingTest(unittest.TestCase):
    """The cases ``fnmatch`` and ``PurePath.match`` get wrong."""

    def test_a_star_does_not_cross_a_separator(self):
        glob = "frontend/lib/*/domain/handler.dart"

        self.assertTrue(
            matches(glob, "frontend/lib/notes/domain/handler.dart"))
        self.assertFalse(
            matches(glob, "frontend/lib/a/b/domain/handler.dart"))

    def test_a_double_star_crosses_separators(self):
        glob = "backend/src/main/kotlin/**"

        self.assertTrue(
            matches(glob, "backend/src/main/kotlin/com/a/Sync.kt"))

    def test_a_double_star_in_the_middle_may_stand_for_nothing(self):
        self.assertTrue(matches("doc/**/security.md", "doc/security.md"))
        self.assertTrue(matches("doc/**/security.md",
                                "doc/a/b/security.md"))

    def test_a_glob_is_anchored_at_the_front(self):
        self.assertFalse(matches("backend/**", "other/backend/Sync.kt"))

    def test_a_glob_is_anchored_at_the_end(self):
        self.assertFalse(matches("doc/security.md",
                                 "doc/security.md.bak"))

    def test_a_question_mark_is_one_character_inside_a_segment(self):
        self.assertTrue(matches("doc/v?.md", "doc/v1.md"))
        self.assertFalse(matches("doc/v?.md", "doc/v10.md"))
        self.assertFalse(matches("doc/v?.md", "doc/v/1.md"))

    def test_a_partial_segment_wildcard_stays_inside_its_segment(self):
        glob = "frontend/lib/*/domain/*_record_handler.dart"

        self.assertTrue(matches(
            glob, "frontend/lib/notes/domain/note_record_handler.dart"))
        self.assertFalse(matches(
            glob, "frontend/lib/notes/domain/other.dart"))


class OverlapTest(unittest.TestCase):
    """``for`` asks what could share a file, not what does."""

    def test_a_directory_above_what_a_glob_binds_overlaps_it(self):
        self.assertTrue(overlaps("frontend/lib/notes/**",
                                 "frontend/lib"))

    def test_a_file_below_what_a_glob_binds_overlaps_it(self):
        self.assertTrue(overlaps("frontend/lib/notes/**",
                                 "frontend/lib/notes/a/b.dart"))

    def test_a_file_that_does_not_exist_yet_overlaps(self):
        self.assertTrue(overlaps("frontend/lib/notes/**",
                                 "frontend/lib/notes/new_screen.dart"))

    def test_a_sibling_directory_does_not_overlap(self):
        self.assertFalse(overlaps("frontend/lib/notes/**",
                                  "frontend/lib/sync"))

    def test_a_query_below_a_file_the_glob_names_does_not_overlap(self):
        self.assertFalse(overlaps("doc/security.md",
                                  "doc/security.md/deeper"))

    def test_a_trailing_slash_is_the_same_query(self):
        self.assertTrue(overlaps("frontend/lib/notes/**",
                                 "frontend/lib/notes/"))

    def test_the_repository_root_overlaps_everything(self):
        self.assertTrue(overlaps("frontend/lib/notes/**", ""))

    def test_a_wildcard_segment_overlaps_any_name(self):
        self.assertTrue(overlaps("frontend/lib/*/domain/**",
                                 "frontend/lib/sync"))


class ReferenceTest(unittest.TestCase):

    def test_a_bare_record_id_carries_no_claim(self):
        reference = Reference.parse("ADR-0001")

        self.assertEqual(reference.record_id, "ADR-0001")
        self.assertIsNone(reference.claim_id)

    def test_a_suffix_is_read_as_the_claim(self):
        reference = Reference.parse(" ADR-0001#r1 ")

        self.assertEqual(reference.record_id, "ADR-0001")
        self.assertEqual(reference.claim_id, "r1")
        self.assertEqual(str(reference), "ADR-0001#r1")


class LoadingTest(CorpusTestCase):

    def test_it_reads_both_directories_into_one_corpus(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{PRINCIPLES}/P001-b.md": record_text(
                id="P001", kind="principle", built=DROP,
                area="process", title="A principle"),
        })

        self.assertEqual([record.id for record in corpus.ordered],
                         ["ADR-0001", "P001"])

    def test_a_record_is_found_by_its_id_in_any_case(self):
        corpus = self.corpus({f"{DECISIONS}/0001-a.md": record_text()})

        self.assertIsNotNone(corpus.record("adr-0001"))

    def test_it_keeps_the_frontmatter_text_comments_and_all(self):
        corpus = self.corpus({f"{DECISIONS}/0001-a.md": record_text()})

        self.assertIn("bin/cairn adr graph ADR-0001",
                      corpus.record("ADR-0001").frontmatter_text)

    def test_it_keeps_the_prose_below_the_frontmatter(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(body="A sentence."),
        })

        self.assertIn("A sentence.", corpus.record("ADR-0001").body)

    def test_an_edge_parses_with_and_without_a_claim_suffix(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{DECISIONS}/0002-b.md": record_text(
                id="ADR-0002", depends_on=["ADR-0001#r1"],
                refines=["ADR-0001"]),
        })
        record = corpus.record("ADR-0002")

        self.assertEqual(record.references("depends_on")[0].claim_id,
                         "r1")
        self.assertIsNone(record.references("refines")[0].claim_id)

    def test_a_file_that_is_not_named_like_a_record_is_not_read(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{DECISIONS}/00-RULES.md": "# Rules\n",
            f"{DECISIONS}/README.md": "# Index\n",
        })

        self.assertEqual(len(corpus.records), 1)
        self.assertEqual(corpus.unreadable, ())

    def test_a_file_without_frontmatter_is_reported_not_skipped(self):
        corpus = self.corpus({f"{DECISIONS}/0001-a.md": "# Just prose\n"})

        self.assertEqual(corpus.unreadable[0].reason,
                         "no YAML frontmatter")

    def test_frontmatter_that_will_not_parse_is_reported(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": "---\nid: [unclosed\n---\n\nx\n",
        })

        self.assertIn("will not parse", corpus.unreadable[0].reason)

    def test_a_record_with_no_id_is_reported(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(id=DROP),
        })

        self.assertEqual(corpus.unreadable[0].reason,
                         "frontmatter declares no id")

    def test_an_id_claimed_twice_names_the_file_that_had_it(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{DECISIONS}/0001-b.md": record_text(),
        })

        self.assertEqual(len(corpus.records), 1)
        self.assertIn("already claimed by", corpus.unreadable[0].reason)

    def test_the_vocabulary_comes_from_the_schema_beside_the_records(self):
        corpus = self.corpus({f"{DECISIONS}/0001-a.md": record_text()})

        self.assertEqual(corpus.vocabulary.edge_kinds,
                         ("refines", "depends_on", "supersedes",
                          "derives_from"))
        self.assertIn("system", corpus.vocabulary.areas)


class CheckFileRulesTest(CorpusTestCase):

    def test_a_well_formed_corpus_has_no_findings(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{PRINCIPLES}/P001-b.md": record_text(
                id="P001", kind="principle", built=DROP,
                area="process"),
        })

        self.assertEqual(messages(findings), [])

    def test_an_id_that_disagrees_with_the_file_name(self):
        findings = self.check({
            f"{DECISIONS}/0009-a.md": record_text(id="ADR-0001"),
        })

        self.assertEqual(rules(findings), ["file"])
        self.assertIn("'0001-'", findings[0].message)

    def test_a_kind_that_disagrees_with_the_directory(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(kind="principle",
                                                  built=DROP),
        })

        self.assertIn("belongs in doc/principles/",
                      " ".join(messages(findings)))

    def test_a_file_that_could_not_be_read_is_a_finding(self):
        findings = self.check({f"{DECISIONS}/0001-a.md": "# prose\n"})

        self.assertEqual(rules(findings), ["file"])


class CheckFieldRulesTest(CorpusTestCase):

    def test_a_required_field_that_is_missing(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(title=DROP),
        })

        self.assertIn("no title:", messages(findings)[0])

    def test_a_field_the_schema_does_not_declare(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(owner="somebody"),
        })

        self.assertIn("unknown field 'owner'", messages(findings)[0])

    def test_a_value_outside_an_enum(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(status="draft"),
        })

        self.assertIn("status: 'draft' is not one of",
                      messages(findings)[0])

    def test_an_area_outside_the_area_vocabulary(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(area="storage"),
        })

        self.assertIn("doc/areas.yml", messages(findings)[0])

    def test_a_decision_with_no_built(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(built=DROP),
        })

        self.assertIn("no built:", messages(findings)[0])

    def test_a_principle_carrying_built(self):
        findings = self.check({
            f"{PRINCIPLES}/P001-a.md": record_text(
                id="P001", kind="principle", area="process",
                built="full"),
        })

        self.assertIn("built: belongs to a decision",
                      messages(findings)[0])

    def test_partial_without_a_note_naming_the_missing_part(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(built="partial"),
        })

        self.assertIn("built_note", messages(findings)[0])

    def test_an_empty_rationale(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(rationale=[]),
        })

        self.assertIn("rationale: has 0 entries", messages(findings)[0])

    def test_an_empty_binds(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(binds=[]),
        })

        self.assertIn("binds: has 0 entries", messages(findings)[0])

    def test_a_date_that_does_not_parse(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(decided="last April"),
        })

        self.assertIn("does not parse as a date", messages(findings)[0])


class CheckClaimRulesTest(CorpusTestCase):

    def claims(self, rationale):
        return self.check({
            f"{DECISIONS}/0001-a.md": record_text(rationale=rationale),
        })

    def test_a_claim_with_no_id(self):
        findings = self.claims([{"kind": "logical", "claim": "So."}])

        self.assertIn("has no id:", messages(findings)[0])

    def test_an_id_that_is_not_r_and_a_number(self):
        findings = self.claims([{"id": "first", "kind": "logical",
                                 "claim": "So."}])

        self.assertIn("is not ^r[0-9]+$", messages(findings)[0])

    def test_the_same_claim_id_twice(self):
        findings = self.claims([
            {"id": "r1", "kind": "logical", "claim": "So."},
            {"id": "r1", "kind": "logical", "claim": "Also."},
        ])

        self.assertIn("used twice", messages(findings)[0])

    def test_a_kind_outside_the_three(self):
        findings = self.claims([{"id": "r1", "kind": "hunch",
                                 "claim": "So."}])

        self.assertIn("kind 'hunch' is not one of",
                      messages(findings)[0])

    def test_a_preference_with_nobody_owning_it(self):
        findings = self.claims([{"id": "r1", "kind": "preference",
                                 "claim": "So."}])

        self.assertIn("a preference carries an owner",
                      messages(findings)[0])

    def test_a_claim_field_the_schema_does_not_declare(self):
        findings = self.claims([{"id": "r1", "kind": "logical",
                                 "claim": "So.", "weight": 3}])

        self.assertIn("unknown field 'weight'", messages(findings)[0])


class CheckEdgeRulesTest(CorpusTestCase):

    def test_an_edge_naming_a_record_that_is_not_there(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(refines=["ADR-0099"]),
        })

        self.assertIn("names no record", messages(findings)[0])

    def test_an_edge_naming_the_record_itself(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(refines=["ADR-0001"]),
        })

        self.assertIn("names this record itself", messages(findings)[0])

    def test_an_edge_naming_a_claim_the_target_has_not_got(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{DECISIONS}/0002-b.md": record_text(
                id="ADR-0002", depends_on=["ADR-0001#r9"]),
        })

        self.assertIn("names a claim ADR-0001 has not got",
                      messages(findings)[0])

    def test_a_cycle_is_reported_as_the_way_round_it(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(refines=["ADR-0002"]),
            f"{DECISIONS}/0002-b.md": record_text(
                id="ADR-0002", depends_on=["ADR-0001"]),
        })

        self.assertEqual(messages(findings),
                         ["cycle: ADR-0001 -> ADR-0002 -> ADR-0001"])

    def test_a_cycle_is_reported_once_however_it_is_reached(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(refines=["ADR-0002"]),
            f"{DECISIONS}/0002-b.md": record_text(
                id="ADR-0002", refines=["ADR-0003"]),
            f"{DECISIONS}/0003-c.md": record_text(
                id="ADR-0003", refines=["ADR-0001", "ADR-0002"]),
        })

        self.assertEqual(len(findings), 2)


class CheckSupersedeRulesTest(CorpusTestCase):

    def test_superseded_with_nothing_superseding_it(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(status="superseded"),
        })

        self.assertIn("no record supersedes it", messages(findings)[0])

    def test_accepted_while_something_supersedes_it(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{DECISIONS}/0002-b.md": record_text(
                id="ADR-0002", supersedes=["ADR-0001"]),
        })

        self.assertIn("ADR-0002 supersedes it", messages(findings)[0])

    def test_an_accepted_record_still_resting_on_a_superseded_one(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(status="superseded"),
            f"{DECISIONS}/0002-b.md": record_text(
                id="ADR-0002", supersedes=["ADR-0001"],
                depends_on=["ADR-0001"]),
        })

        self.assertIn("an accepted record should not rest on it",
                      messages(findings)[0])

    def test_the_supersedes_edge_itself_is_not_that_finding(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(status="superseded"),
            f"{DECISIONS}/0002-b.md": record_text(
                id="ADR-0002", supersedes=["ADR-0001"]),
        })

        self.assertEqual(messages(findings), [])


class CheckPathRulesTest(CorpusTestCase):

    def test_a_binds_glob_matching_no_file_in_the_working_tree(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(binds=["nowhere/**"]),
        })

        self.assertIn("matches no file in the working tree",
                      messages(findings)[0])

    def test_a_detail_path_that_is_not_there(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(
                detail=["doc/missing.md"]),
        })

        self.assertIn("is not a file in the working tree",
                      messages(findings)[0])

    def test_without_a_present_list_the_path_rules_say_nothing(self):
        findings = self.check(
            {f"{DECISIONS}/0001-a.md": record_text(binds=["nowhere/**"])},
            present=())

        self.assertEqual(messages(findings), [])


class WorkingTreeCheckTest(unittest.TestCase):
    """``adr check`` against a tree, not against a handed-in list.

    Every other case above passes ``present`` as a literal, which can
    say nothing about what git answers. These write into a repository
    and drive the command, because what is claimed is the join.
    """

    def setUp(self):
        self.root = write_corpus({})
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / ".cairn").mkdir()
        (self.root / ".cairn" / "cairn.yml").write_text(
            "# the defaults, which is this corpus's layout\n",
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
        self.git("commit", "--quiet", "-m", "the records as they were")

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def check(self) -> tuple[int, str]:
        out, err = StringIO(), StringIO()
        here = os.getcwd()
        os.chdir(self.root)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = main(["adr", "check"])
        finally:
            os.chdir(here)
        return code, out.getvalue()

    def test_a_record_binding_a_file_written_this_session_is_no_finding(
            self):
        self.commit()
        self.write("doc/written.md", "# Written, never staged\n")
        self.write(f"{DECISIONS}/0001-a.md",
                   record_text(binds=["doc/written.md"]))

        code, output = self.check()

        self.assertEqual(code, EXIT_OK, output)
        self.assertIn("no findings", output)

    def test_a_record_binding_only_a_path_the_tree_has_lost_is_a_finding(
            self):
        self.write("doc/removed.md", "# Here for now\n")
        self.write(f"{DECISIONS}/0001-a.md",
                   record_text(binds=["doc/removed.md"]))
        self.commit()
        (self.root / "doc" / "removed.md").unlink()

        code, output = self.check()

        self.assertEqual(code, EXIT_FINDINGS, output)
        self.assertIn("matches no file in the working tree", output)

    def test_an_ignored_path_is_invisible_to_binds(self):
        self.write(".gitignore", "build/\n")
        self.write("build/generated.md", "# Rebuilt, never kept\n")
        self.write(f"{DECISIONS}/0001-a.md",
                   record_text(binds=["build/**"]))
        self.commit()

        code, output = self.check()

        self.assertEqual(code, EXIT_FINDINGS, output)
        self.assertIn("matches no file in the working tree", output)


class CheckDerivedRuleTest(CorpusTestCase):

    def test_a_record_that_lost_the_derived_edges_comment(self):
        findings = self.check({
            f"{DECISIONS}/0001-a.md": record_text(derived=False),
        })

        self.assertEqual(rules(findings), ["derived"])
        self.assertIn("cairn adr graph ADR-0001",
                      messages(findings)[0])

    def test_the_prefix_a_reader_invokes_it_by_is_not_the_rule(self):
        """'bin/cairn' is how cairn is run inside its own checkout and
        resolves to nothing in a project that installed it; obliging
        every consuming project to write that form would oblige it to
        write a path that does not work there."""
        text = record_text().replace("bin/cairn adr graph",
                                     "cairn adr graph")

        findings = self.check({f"{DECISIONS}/0001-a.md": text})

        self.assertNotIn("derived", rules(findings))

    def test_a_comment_naming_another_record_does_not_count(self):
        text = record_text(derived=False).replace(
            "---\n", "---\n#   bin/cairn adr graph ADR-0002\n", 1)

        findings = self.check({f"{DECISIONS}/0001-a.md": text})

        self.assertEqual(rules(findings), ["derived"])


class GraphTest(CorpusTestCase):

    def setUp(self):
        self.corpus_ = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{DECISIONS}/0002-b.md": record_text(
                id="ADR-0002", refines=["ADR-0001"],
                depends_on=["ADR-0099"]),
            f"{PRINCIPLES}/P001-c.md": record_text(
                id="P001", kind="principle", area="process",
                built=DROP),
        })

    def graph(self, record_id, tasks=()):
        return graph_of(self.corpus_, self.corpus_.record(record_id),
                        tasks)

    def test_a_forward_edge_carries_the_target_s_title(self):
        forward = self.graph("ADR-0002").forward["refines"]

        self.assertEqual(forward[0].record_id, "ADR-0001")
        self.assertEqual(forward[0].title, "A decision")

    def test_a_forward_edge_to_nothing_is_still_listed(self):
        forward = self.graph("ADR-0002").forward["depends_on"]

        self.assertEqual(forward[0].record_id, "ADR-0099")
        self.assertEqual(forward[0].title, "")

    def test_the_reverse_is_computed_from_the_forward_edges(self):
        reverse = self.graph("ADR-0001").reverse["refines"]

        self.assertEqual([link.record_id for link in reverse],
                         ["ADR-0002"])

    def test_a_record_nothing_points_at_has_empty_reverse_edges(self):
        graph = self.graph("P001")

        self.assertEqual(graph.reverse["derives_from"], ())

    def test_every_edge_kind_is_present_in_both_directions(self):
        graph = self.graph("ADR-0001")

        self.assertEqual(set(graph.forward), set(graph.reverse))
        self.assertEqual(len(graph.forward), 4)

    def test_the_tasks_it_is_given_travel_with_the_graph(self):
        tasks = (TaskLink(id="F066", status="ready", title="A task"),)

        self.assertEqual(self.graph("P001", tasks).tasks, tasks)


class RestsOnTest(CorpusTestCase):

    def setUp(self):
        self.corpus_ = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(rationale=[
                {"id": "r1", "kind": "empirical", "claim": "590 ms.",
                 "evidence": "../design-notes/a-note.md"},
                {"id": "r12", "kind": "logical", "claim": "Elsewhere."},
            ]),
            f"{DECISIONS}/0002-b.md": record_text(
                id="ADR-0002", depends_on=["ADR-0001#r1"]),
            f"{DECISIONS}/0003-c.md": record_text(
                id="ADR-0003",
                body="This rests on ADR-0001#r1 in a sentence."),
            f"{DECISIONS}/0004-d.md": record_text(
                id="ADR-0004", body="Unrelated to ADR-0001#r12."),
        })

    def test_the_claim_itself_comes_back_with_its_evidence(self):
        answer = rests_on(self.corpus_, "ADR-0001#r1")

        self.assertEqual(answer.claim.kind, "empirical")
        self.assertEqual(answer.claim.evidence,
                         "../design-notes/a-note.md")

    def test_a_typed_edge_is_found_and_named_by_its_kind(self):
        answer = rests_on(self.corpus_, "ADR-0001#r1")

        self.assertEqual([(edge.record_id, edge.edge)
                          for edge in answer.edges],
                         [("ADR-0002", "depends_on")])

    def test_a_prose_mention_is_found_with_the_line_it_is_on(self):
        answer = rests_on(self.corpus_, "ADR-0001#r1")

        self.assertEqual([mention.record_id
                          for mention in answer.prose], ["ADR-0003"])
        self.assertGreater(answer.prose[0].line, 1)

    def test_the_line_is_the_one_the_file_would_open_at(self):
        answer = rests_on(self.corpus_, "ADR-0001#r1")
        mention = answer.prose[0]
        text = (self.corpus_.root / mention.path).read_text()

        self.assertIn("ADR-0001#r1",
                      text.splitlines()[mention.line - 1])

    def test_a_longer_claim_id_starting_the_same_is_not_a_mention(self):
        answer = rests_on(self.corpus_, "ADR-0001#r1")

        self.assertNotIn("ADR-0004",
                         [mention.record_id
                          for mention in answer.prose])

    def test_the_two_kinds_of_reference_are_kept_apart(self):
        answer = rests_on(self.corpus_, "ADR-0001#r1")

        self.assertNotIn("ADR-0002", [mention.record_id
                                      for mention in answer.prose])

    def test_a_claim_nothing_references_answers_empty(self):
        answer = rests_on(self.corpus_, "ADR-0001#r12")

        self.assertEqual(answer.edges, ())

    def test_a_reference_without_a_claim_is_refused_with_the_ids(self):
        with self.assertRaises(AdrError) as refusal:
            rests_on(self.corpus_, "ADR-0001")

        self.assertIn("r1 r12", str(refusal.exception))

    def test_a_claim_the_record_has_not_got_is_refused(self):
        with self.assertRaises(AdrError) as refusal:
            rests_on(self.corpus_, "ADR-0001#r9")

        self.assertIn("its claims are r1 r12", str(refusal.exception))

    def test_a_record_that_is_not_there_is_refused(self):
        with self.assertRaises(AdrError) as refusal:
            rests_on(self.corpus_, "ADR-0099#r1")

        self.assertIn("no record with id", str(refusal.exception))


class ListingTest(CorpusTestCase):

    def test_one_line_per_record_carrying_the_same_six_fields(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{PRINCIPLES}/P001-b.md": record_text(
                id="P001", kind="principle", area="process",
                built=DROP, title="A principle"),
        })

        lines = record_lines(corpus)

        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0].split(), ["ADR-0001", "decision",
                                            "system", "accepted",
                                            "full", "A", "decision"])
        self.assertIn(" - ", lines[1])

    def test_the_table_renders_a_decision_as_the_index_writes_it(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-server-never-reads.md": record_text(
                title="The server never reads note content"),
        })

        self.assertEqual(index_table(corpus)[2],
                         "| [0001](0001-server-never-reads.md) | The "
                         "server never reads note content | System | "
                         "Accepted, built |")

    def test_a_partial_record_names_the_part_that_is_missing(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(
                built="partial", built_note="no manual reordering yet"),
        })

        self.assertIn("Accepted, partly built; no manual reordering yet",
                      index_table(corpus)[2])

    def test_a_superseded_record_names_its_successor(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(status="superseded"),
            f"{DECISIONS}/0002-records-on-the-wire.md": record_text(
                id="ADR-0002", supersedes=["ADR-0001"]),
        })

        self.assertIn("Superseded by "
                      "[0002](0002-records-on-the-wire.md)",
                      index_table(corpus)[2])

    def test_the_table_indexes_the_decisions_only(self):
        corpus = self.corpus({
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{PRINCIPLES}/P001-b.md": record_text(
                id="P001", kind="principle", area="process",
                built=DROP),
        })

        self.assertEqual(len(index_table(corpus)), 3)


class CommandTest(unittest.TestCase):
    """The commands, driven through the top-level parser.

    They read the fixture project, which is the corpus they are about.
    No command takes a corpus directory — cairn reads the records of
    the repository it is *run in* — so the way to point one at the
    fixture is to run it there.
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

    def test_for_names_the_records_binding_a_directory(self):
        code, output = self.run_command("adr", "for", "lib/notes")

        self.assertEqual(code, EXIT_OK)
        self.assertIn("ADR-0001", output)

    def test_for_says_so_where_no_record_binds(self):
        code, output = self.run_command("adr", "for",
                                        "nowhere/at/all.txt")

        self.assertEqual(code, EXIT_OK)
        self.assertIn("no record binds", output)

    def test_for_answers_one_section_per_path(self):
        _, output = self.run_command("adr", "for", "doc/areas.yml",
                                     "nowhere/at/all.txt")

        self.assertIn("doc/areas.yml", output)
        self.assertIn("no record binds", output)

    def test_for_json_parses_and_names_the_globs_that_matched(self):
        _, output = self.run_command("adr", "for", "lib/notes",
                                     "--json")
        payload = json.loads(output)

        self.assertEqual(payload["paths"][0]["path"], "lib/notes")
        self.assertTrue(payload["paths"][0]["records"][0]["matched"])

    def test_graph_prints_both_directions_of_an_edge(self):
        code, output = self.run_command("adr", "graph", "ADR-0001")

        self.assertEqual(code, EXIT_OK)
        self.assertIn("refined by", output)
        self.assertIn("derives_from", output)

    def test_graph_says_so_when_the_roadmap_tool_is_not_there(self):
        """The tasks at the far end of ``derives_from`` are roady's.

        The absence is arranged rather than assumed: a developer who
        has linked roady onto their PATH — which the README tells them
        to do — would otherwise get the answer instead of the warning,
        and a test that passes only on an uninstalled machine is not
        testing the degradation. ``bin/tests/test_provider.py`` drives
        the answer itself.
        """
        empty = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)
        path = os.environ.get("PATH", "")
        os.environ["PATH"] = str(empty)
        self.addCleanup(os.environ.__setitem__, "PATH", path)
        out, err = StringIO(), StringIO()
        here = os.getcwd()
        os.chdir(PROJECT)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = main(["adr", "graph", "P001"])
        finally:
            os.chdir(here)

        self.assertEqual(code, EXIT_OK)
        self.assertIn("derives_from", out.getvalue())
        self.assertIn("tasks", out.getvalue())
        self.assertIn("warning:", err.getvalue())
        self.assertIn("roady", err.getvalue())

    def test_graph_json_keys_the_reverse_edges_by_their_own_names(self):
        _, output = self.run_command("adr", "graph", "ADR-0002",
                                     "--json")
        payload = json.loads(output)

        self.assertIn("refined_by", payload["reverse"])
        self.assertIn("refines", payload["forward"])

    def test_graph_refuses_an_id_that_is_not_a_record(self):
        code, _ = self.run_command("adr", "graph", "ADR-9999")

        self.assertEqual(code, EXIT_ERROR)

    def test_rests_on_refuses_a_reference_naming_no_claim(self):
        code, _ = self.run_command("adr", "rests-on", "ADR-0001")

        self.assertEqual(code, EXIT_ERROR)

    def test_rests_on_answers_a_claim_nothing_rests_on(self):
        code, output = self.run_command("adr", "rests-on",
                                        "ADR-0001#r1")

        self.assertEqual(code, EXIT_OK)
        self.assertIn("by edge", output)

    def test_rests_on_json_parses(self):
        _, output = self.run_command("adr", "rests-on", "ADR-0001#r1",
                                     "--json")

        self.assertEqual(json.loads(output)["claim"]["id"], "r1")

    def test_list_prints_one_line_per_record(self):
        _, output = self.run_command("adr", "list")

        self.assertEqual(len(output.strip().splitlines()), 3)

    def test_list_table_prints_the_index_header(self):
        _, output = self.run_command("adr", "list", "--table")

        self.assertTrue(
            output.startswith("| # | Decision | Area | Status |"))

    def test_list_json_carries_the_whole_frontmatter(self):
        _, output = self.run_command("adr", "list", "--json")
        first = json.loads(output)["records"][0]

        self.assertIn("rationale", first)
        self.assertIn("binds", first)

    def test_a_table_and_json_cannot_be_asked_for_together(self):
        with self.assertRaises(SystemExit):
            self.run_command("adr", "list", "--table", "--json")

    def test_audit_counts_the_records_and_the_verdicts(self):
        code, output = self.run_command("adr", "audit")

        self.assertEqual(code, EXIT_OK)
        self.assertIn("3 records, scope all", output)
        self.assertIn("2 verdicts: 1 current, 1 stale", output)

    def test_audit_names_the_record_that_made_a_verdict_stale(self):
        _, output = self.run_command("adr", "audit")

        self.assertIn("stale", output)
        self.assertIn("P001 changed", output)

    def test_audit_lists_a_record_no_pass_has_read(self):
        _, output = self.run_command("adr", "audit")

        self.assertIn("never read", output)
        self.assertIn("P001      Say it once", output)

    def test_audit_names_the_ledger_it_read(self):
        _, output = self.run_command("adr", "audit")

        self.assertIn("ledger: doc/adr/audit-ledger.yml", output)

    def test_audit_stays_inside_eighty_columns(self):
        """A verdict's summary is prose of any length, so it wraps."""
        _, output = self.run_command("adr", "audit")

        for line in output.splitlines():
            with self.subTest(line=line):
                self.assertLessEqual(len(line), 80)

    def test_audit_json_carries_the_records_verdicts_and_unread(self):
        _, output = self.run_command("adr", "audit", "--json")
        payload = json.loads(output)

        self.assertEqual("all", payload["scope"])
        self.assertEqual(3, len(payload["records"]))
        self.assertEqual(["P001"], payload["unread"])
        self.assertEqual([True, False],
                         [entry["current"]
                          for entry in payload["verdicts"]])

    def test_audit_json_says_which_record_each_hash_is(self):
        _, output = self.run_command("adr", "audit", "--json")
        first = json.loads(output)["records"][0]

        self.assertEqual("ADR-0001", first["id"])
        self.assertEqual(12, len(first["hash"]))
        self.assertTrue(first["read"])

    def test_audit_is_an_answer_and_never_a_finding(self):
        """Nothing judged yet is a state to report, not a failure: the
        exit code stays ``check``'s alone."""
        code, _ = self.run_command("adr", "audit")

        self.assertEqual(EXIT_OK, code)


def _ledger(read: dict | None = None,
            verdicts: list[str] | None = None) -> str:
    """A ledger file: one pass, and the verdicts given."""
    lines = ["passes:", "  - date: 2026-01-01", "    scope: all"]
    if read:
        lines.append("    read:")
        lines.extend(f"      {name}: {digest}"
                     for name, digest in read.items())
    if verdicts:
        lines.append("verdicts:")
        lines.extend(verdicts)
    return "\n".join(lines) + "\n"


def _verdict(kind: str = "contradiction",
             records: list[str] | None = None,
             at: dict | None = None) -> str:
    """One verdict entry, indented as a list item of ``verdicts``."""
    named = records or ["ADR-0001", "ADR-0002"]
    lines = [f"  - id: V001",
             f"    kind: {kind}",
             f"    records: [{', '.join(named)}]",
             f"    summary: They disagree.",
             f"    judged: 2026-01-01",
             f"    at:"]
    lines.extend(f"      {name}: {digest}"
                 for name, digest in (at or {}).items())
    return "\n".join(lines)


def _hashes(corpus, *ids: str) -> dict:
    return {record_id: record_hash(corpus.root, corpus.record(record_id))
            for record_id in ids}


class AuditTest(unittest.TestCase):
    """The bookkeeping around a judgement, which is cairn's whole share.

    Whether two records contradict each other is never asked here. What
    is asked is which records a pass would be handed, and whether the
    verdicts it left still describe the records they were made about.
    """

    def audit(self, ledger: str | None = None, **files):
        """A corpus of one or more records, with an optional ledger."""
        root = write_corpus(files)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        if ledger is not None:
            (root / DECISIONS / "audit-ledger.yml").write_text(
                ledger, encoding="utf-8")
        configuration = Configuration.defaults(root)
        corpus = load_corpus(configuration)
        return corpus, auditing.audit(
            corpus, load_ledger(configuration.adr_audit_ledger))

    def one_record(self, ledger: str | None = None):
        return self.audit(ledger, **{
            f"{DECISIONS}/0001-a.md": record_text(),
        })

    def two_records(self, ledger: str | None = None):
        return self.audit(ledger, **{
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{DECISIONS}/0002-b.md": record_text(
                id="ADR-0002", title="Another decision"),
        })

    def test_a_corpus_no_pass_has_read_reports_every_record(self):
        _, answer = self.two_records()

        self.assertEqual(("ADR-0001", "ADR-0002"),
                         tuple(record.id for record in answer.unread))

    def test_a_ledger_that_is_not_there_is_empty_rather_than_an_error(self):
        corpus, answer = self.one_record()

        self.assertFalse(answer.ledger.exists)
        self.assertEqual((), answer.ledger.passes)
        self.assertEqual((), answer.judged)

    def test_a_record_a_pass_read_at_its_current_content_is_read(self):
        corpus, _ = self.one_record()
        digest = record_hash(corpus.root, corpus.record("ADR-0001"))

        _, answer = self.one_record(_ledger(read={"ADR-0001": digest}))

        self.assertEqual((), answer.unread)

    def test_a_record_edited_since_the_pass_that_read_it_is_unread(self):
        _, answer = self.one_record(
            _ledger(read={"ADR-0001": "0000deadbeef"}))

        self.assertEqual(("ADR-0001",),
                         tuple(record.id for record in answer.unread))

    def test_a_verdict_whose_records_are_unchanged_is_current(self):
        corpus, _ = self.two_records()
        at = _hashes(corpus, "ADR-0001", "ADR-0002")

        _, answer = self.two_records(
            _ledger(verdicts=[_verdict(at=at)]))

        self.assertEqual(1, len(answer.current))
        self.assertEqual((), answer.stale)

    def test_a_verdict_goes_stale_when_one_named_record_moves(self):
        corpus, _ = self.two_records()
        at = _hashes(corpus, "ADR-0001", "ADR-0002")
        at["ADR-0002"] = "0000deadbeef"

        _, answer = self.two_records(
            _ledger(verdicts=[_verdict(at=at)]))

        self.assertEqual((), answer.current)
        self.assertEqual(("ADR-0002",), answer.stale[0].moved)
        self.assertEqual("ADR-0002 changed", answer.stale[0].reason)

    def test_a_verdict_naming_a_record_the_corpus_lost_says_it_is_gone(self):
        corpus, _ = self.one_record()
        at = _hashes(corpus, "ADR-0001")
        at["ADR-0099"] = "0000deadbeef"

        _, answer = self.one_record(_ledger(verdicts=[
            _verdict(records=["ADR-0001", "ADR-0099"], at=at)]))

        self.assertEqual(("ADR-0099",), answer.stale[0].missing)
        self.assertEqual("ADR-0099 gone", answer.stale[0].reason)

    def test_a_dismissal_expires_the_same_way_a_finding_does(self):
        """The point of the ledger: a settled false alarm is not
        re-argued, until the records it was about actually change."""
        _, answer = self.two_records(_ledger(verdicts=[
            _verdict(kind="dismissed",
                     at={"ADR-0001": "0000deadbeef",
                         "ADR-0002": "0000deadbeef"})]))

        self.assertEqual("dismissed", answer.stale[0].verdict.kind)

    def test_a_hash_is_over_the_file_so_a_whitespace_edit_moves_it(self):
        corpus, _ = self.one_record()
        record = corpus.record("ADR-0001")
        before = record_hash(corpus.root, record)
        path = corpus.root / record.path
        path.write_text(path.read_text(encoding="utf-8") + "\n",
                        encoding="utf-8")

        self.assertNotEqual(before, record_hash(corpus.root, record))

    def test_a_principle_is_audited_beside_the_decisions(self):
        """A decision contradicting a principle is the find this is
        for, so the corpus handed over is both directories."""
        _, answer = self.audit(None, **{
            f"{DECISIONS}/0001-a.md": record_text(),
            f"{PRINCIPLES}/P001-a-principle.md": record_text(
                id="P001", kind="principle", title="A principle",
                area="process", built=DROP),
        })

        self.assertEqual(("ADR-0001", "P001"),
                         tuple(record.id for record in answer.records))

    def test_the_hash_of_every_record_is_reported_beside_it(self):
        corpus, answer = self.two_records()

        self.assertEqual(
            {record.id: record_hash(corpus.root, record)
             for record in corpus.ordered},
            dict(answer.hashes))

    def test_a_ledger_that_will_not_parse_is_an_error_naming_it(self):
        with self.assertRaises(AdrError) as raised:
            self.one_record("passes: [oh: no: yes\n")

        self.assertIn("audit-ledger.yml", str(raised.exception))

    def test_a_ledger_whose_verdicts_are_not_a_list_is_refused(self):
        with self.assertRaises(AdrError) as raised:
            self.one_record("verdicts: a string\n")

        self.assertIn("verdicts is not a list", str(raised.exception))

    def test_a_verdict_that_is_not_a_mapping_is_refused(self):
        with self.assertRaises(AdrError) as raised:
            self.one_record("verdicts:\n  - just a string\n")

        self.assertIn("not a mapping", str(raised.exception))

    def test_a_record_read_by_any_earlier_pass_counts_as_read(self):
        """A record reverted to what it said two passes ago has been
        judged at that content, so the union is what is asked."""
        corpus, _ = self.one_record()
        digest = record_hash(corpus.root, corpus.record("ADR-0001"))
        ledger = (f"passes:\n"
                  f"  - date: 2026-01-01\n"
                  f"    scope: all\n"
                  f"    read:\n"
                  f"      ADR-0001: {digest}\n"
                  f"  - date: 2026-02-01\n"
                  f"    scope: all\n"
                  f"    read:\n"
                  f"      ADR-0001: 0000deadbeef\n")

        _, answer = self.one_record(ledger)

        self.assertEqual((), answer.unread)


class TheFixtureProjectTest(unittest.TestCase):
    """The rules run over a whole corpus rather than over one record.

    Every test above builds the record it is about. These read the
    fixture project entire, which is the only thing here that can fail
    the way a real corpus fails: a glob that matches nothing, an edge to
    a record nobody wrote, a record whose file name and id disagree.

    A project's own corpus is guarded by its own pre-commit hook running
    ``cairn adr check``. That is where "the hook misses --no-verify"
    belongs, and it is not this repository.
    """

    def test_the_fixture_project_s_records_are_well_formed(self):
        corpus = load_corpus(HERE)
        present = tuple(path.as_posix()
                        for path in present_files(HERE.root))

        findings = checking.check(corpus, present)

        self.assertEqual([str(finding) for finding in findings], [])

    def test_check_reports_a_finding_as_an_answer_not_a_failure(self):
        self.assertEqual(EXIT_FINDINGS, 2)

    def test_every_glob_overlaps_the_directory_above_what_it_binds(self):
        """A glob ``overlaps`` misses is a decision an agent never
        sees, which is the failure this group exists to prevent."""
        for record in load_corpus(HERE).ordered:
            for glob in record.binds:
                above = PurePosixPath(glob).parent.as_posix()
                with self.subTest(glob=glob):
                    self.assertTrue(overlaps(glob, above))

    def test_every_glob_overlaps_a_file_it_matches(self):
        present = tuple(path.as_posix()
                        for path in present_files(HERE.root))
        globs = {glob for record in load_corpus(HERE).ordered
                 for glob in record.binds}

        self.assertGreater(len(globs), 1)
        for glob in sorted(globs):
            with self.subTest(glob=glob):
                found = [path for path in present if matches(glob, path)]
                self.assertTrue(found, f"{glob} matches nothing")
                self.assertTrue(overlaps(glob, found[0]))
                self.assertTrue(overlaps(
                    glob, PurePosixPath(found[0]).parent.as_posix()))

    def test_no_module_in_the_group_writes_anything(self):
        """The property the group is worth having, and the one the
        audit's ledger could have cost it. cairn reads that file; the
        skill writes it."""
        group = Path(__file__).resolve().parents[1] / "cairn_lib" / "adr"
        forbidden = ("write_text(", "write_bytes(", ".mkdir(",
                     ".touch(", ".unlink(", "shutil.")

        for module in sorted(group.glob("*.py")):
            source = module.read_text(encoding="utf-8")
            for call in forbidden:
                with self.subTest(module=module.name, call=call):
                    self.assertNotIn(call, source)

    def test_every_record_says_its_reverse_edges_are_derived(self):
        for record in load_corpus(HERE).ordered:
            with self.subTest(record=record.id):
                self.assertIn(f"bin/cairn adr graph {record.id}",
                              record.frontmatter_text)


if __name__ == "__main__":
    unittest.main()
