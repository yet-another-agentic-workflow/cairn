"""Tests for the one place this tool parses and writes YAML.

Every loader now asks this module for a document rather than PyYAML, so
what is pinned here is the contract they were written against: an empty
file is ``None`` and not an empty mapping, a malformed one raises the
error they all catch, and what ``render`` writes ``parse`` reads back.

The parser this picks is an implementation detail — the C one where the
binding was built, the Python one where it was not — and the tests do
not name it. What they check is that the choice changed no answer, which
is the only reason it may be made silently.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cairn_lib.documents import (  # noqa: E402
    MalformedDocument,
    parse,
    render,
)


class ParsingTest(unittest.TestCase):

    def test_a_mapping_comes_back_as_plain_data(self):
        self.assertEqual({"id": "P001", "binds": ["bin/**"]},
                         parse("id: P001\nbinds:\n  - bin/**\n"))

    def test_an_empty_document_is_none_rather_than_an_empty_mapping(self):
        """The loaders tell the two apart: a file that said nothing and
        a file that said ``{}`` are different answers."""
        self.assertIsNone(parse(""))
        self.assertEqual({}, parse("{}"))

    def test_a_malformed_document_raises_what_the_loaders_catch(self):
        with self.assertRaises(MalformedDocument):
            parse("judged: [oops\n")

    def test_a_date_is_a_date_and_not_a_string(self):
        """``adr/loading.py`` compares ``decided:`` as a date."""
        from datetime import date

        self.assertEqual({"decided": date(2026, 8, 17)},
                         parse("decided: 2026-08-17\n"))

    def test_a_tag_no_safe_parser_allows_is_refused(self):
        """Safe, not full: a record is data, never a constructor."""
        with self.assertRaises(MalformedDocument):
            parse("!!python/object/apply:os.system ['echo']\n")


class RenderingTest(unittest.TestCase):

    def test_what_it_writes_it_reads_back(self):
        document = {"id": "ADR-0001", "areas": ["sync", "notes"],
                    "nested": {"a": 1}}

        self.assertEqual(document, parse(render(document)))

    def test_keys_keep_the_order_they_were_built_in(self):
        """A record a person reads next is not an alphabetical one."""
        written = render({"id": "P001", "area": "process",
                          "abstract": "…"})

        self.assertEqual(["id:", "area:", "abstract:"],
                         [line.split()[0] for line in
                          written.splitlines()])

    def test_a_non_ascii_value_stays_readable(self):
        self.assertIn("über", render({"title": "über alles"}))


if __name__ == "__main__":
    unittest.main()
