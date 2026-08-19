"""Tests for the one place this tool parses YAML.

Every loader now asks this module for a document rather than PyYAML, so
what is pinned here is the contract they were written against: an empty
file is ``None`` and not an empty mapping, a malformed one raises the
error they all catch, and a date comes back as a date.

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

from roady_lib.documents import (  # noqa: E402
    MalformedDocument,
    parse,
)


class ParsingTest(unittest.TestCase):

    def test_a_mapping_comes_back_as_plain_data(self):
        self.assertEqual({"id": "F072", "components": ["meta"]},
                         parse("id: F072\ncomponents:\n  - meta\n"))

    def test_an_empty_document_is_none_rather_than_an_empty_mapping(self):
        """The loaders tell the two apart: a file that said nothing and
        a file that said ``{}`` are different answers."""
        self.assertIsNone(parse(""))
        self.assertEqual({}, parse("{}"))

    def test_a_malformed_document_raises_what_the_loaders_catch(self):
        with self.assertRaises(MalformedDocument):
            parse("components: [oops\n")

    def test_a_date_is_a_date_and_not_a_string(self):
        """``roadmap/loading.py`` compares ``created:`` as a date."""
        from datetime import date

        self.assertEqual({"created": date(2026, 8, 17)},
                         parse("created: 2026-08-17\n"))

    def test_a_tag_no_safe_parser_allows_is_refused(self):
        """Safe, not full: a record is data, never a constructor."""
        with self.assertRaises(MalformedDocument):
            parse("!!python/object/apply:os.system ['echo']\n")


if __name__ == "__main__":
    unittest.main()
