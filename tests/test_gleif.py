import json
import unittest
from urllib.parse import parse_qsl, urlparse

from tests.helpers import ROOT

from caravan import fetch, gleif

FIX = ROOT / "tests" / "fixtures" / "gleif" / "search.json"
NOW = "2026-12-11T10:00:00Z"


class ParseTests(unittest.TestCase):
    def test_parse_records(self):
        recs = gleif.parse(FIX.read_bytes(), NOW)
        self.assertEqual(len(recs), 3)
        r = recs[0]
        self.assertEqual((r["lei"], r["legal_name"], r["country"], r["entity_status"], r["registration_status"],
                          r["last_update"]),
                         ("529900TESTFIXTURE001", "Ipak Yoli Savdo MChJ", "UZ", "ACTIVE", "ISSUED", "2026-05-01T08:00:00Z"))
        self.assertEqual(r["other_names"], ["Ipak Yoli Trade LLC"])
        self.assertEqual(r["gaps"], [])

    def test_missing_nested_keys_are_gaps_not_errors(self):
        r = gleif.parse(FIX.read_bytes(), NOW)[2]
        self.assertEqual(r["other_names"], [])
        self.assertIsNone(r["entity_status"])
        self.assertIsNone(r["registration_status"])
        self.assertIsNone(r["last_update"])
        self.assertEqual(sorted(r["gaps"]), ["entity_status", "last_update", "registration_status"])

    def test_empty_data_is_no_records(self):
        self.assertEqual(gleif.parse(b'{"data": []}', NOW), [])

    def test_wrong_shape_is_invalid(self):
        for bad in (b"not json", b"[]", b'{"data": {}}', b'{"nodata": 1}', b'{"data": [1]}', b'{"data": [{"id": "x"}]}',
                    b'{"data": [{"attributes": {"entity": 5}}]}', b"\xff\xfe"):
            with self.subTest(bad=bad):
                with self.assertRaises(gleif.GleifInvalid):
                    gleif.parse(bad, NOW)


class UrlTests(unittest.TestCase):
    def test_lei_query_has_only_name_and_country(self):
        for name in ("Ipak Yoli Savdo", "A&B#C=D", "x&filter[lei]=1", "Şişli Ticaret A.Ş.", "ООО Ромашка", "a%26b", "q\n&page[size]=200"):
            with self.subTest(name=name):
                url = fetch.build_url("gleif", name=name, country="UZ")
                self.assertTrue(url.startswith("https://api.gleif.org/api/v1/lei-records?"))
                self.assertNotIn("#", url)
                pairs = parse_qsl(urlparse(url).query, keep_blank_values=True)
                self.assertEqual([k for k, _ in pairs],
                                 ["filter[fulltext]", "filter[entity.legalAddress.country]", "page[size]"])
                self.assertEqual(dict(pairs)["filter[fulltext]"], name)
                self.assertEqual(dict(pairs)["filter[entity.legalAddress.country]"], "UZ")
                self.assertEqual(dict(pairs)["page[size]"], "10")

    def test_source_limits_kept(self):
        src = fetch.source("gleif")
        self.assertEqual((src["max_bytes"], src["redirect_hosts"]), (5 * 1024 * 1024, []))
        self.assertIn("GLEIF", src["credit"])
