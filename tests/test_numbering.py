import unittest
from pathlib import Path

from tests.helpers import temp_dir
from caravan import io_utf8
from caravan.numbering import Counter


class NumberingTest(unittest.TestCase):
    def test_numbering(self):
        with temp_dir() as d:
            c = Counter(d)
            self.assertEqual(c.finalize("doc-a", "PI", 2026), "PI-2026-0001")
            self.assertEqual(c.finalize("doc-a", "PI", 2026), "PI-2026-0001")  # same doc, same number
            self.assertEqual(c.finalize("doc-b", "PI", 2026), "PI-2026-0002")
            self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h1"), "PI-2026-0001 Rev. 1")
            self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h2"), "PI-2026-0001 Rev. 2")
            c.cancel("PI-2026-0002")
            self.assertEqual(c.status("PI-2026-0002"), "cancelled")
            self.assertEqual(c.finalize("doc-c", "PI", 2026), "PI-2026-0003")
            self.assertEqual(c.finalize("doc-d", "PI", 2027), "PI-2027-0001")
            self.assertEqual(Counter(d).finalize("doc-a", "PI", 2026), "PI-2026-0001")  # state survives reload
            with self.assertRaises(ValueError) as cm:
                c.finalize("doc-b", "PI", 2026)
            self.assertIn("PI-2026-0002", str(cm.exception))
            self.assertIn("doc_id", str(cm.exception))

    def test_same_doc_keeps_first_number(self):
        with temp_dir() as d:
            c = Counter(d)
            self.assertEqual(c.finalize("doc-a", "PI", 2026), "PI-2026-0001")
            self.assertEqual(c.finalize("doc-a", "PI", 2027), "PI-2026-0001")

    def test_finalize_with_content_hash(self):
        with temp_dir() as d:
            c = Counter(d)
            self.assertEqual(c.finalize("doc-a", "PI", 2026, "h1"), "PI-2026-0001")
            self.assertEqual(c.finalize("doc-a", "PI", 2026, "h1"), "PI-2026-0001")  # same content, same number
            with self.assertRaises(ValueError) as cm:
                c.finalize("doc-a", "PI", 2026, "h2")
            self.assertEqual(str(cm.exception), "PI-2026-0001 was issued with different content; use doc revise")
            self.assertEqual(Counter(d).finalize("doc-a", "PI", 2026, "h1"), "PI-2026-0001")  # hash is stored

    def test_entry_without_hash_takes_it_on_next_finalize(self):
        with temp_dir() as d:
            c = Counter(d)
            c.finalize("doc-a", "PI", 2026)  # an older counters.json: no hash stored
            self.assertEqual(c.finalize("doc-a", "PI", 2026, "h1"), "PI-2026-0001")
            with self.assertRaises(ValueError):
                c.finalize("doc-a", "PI", 2026, "h2")

    def test_knows_and_is_proforma_ref(self):
        from caravan.numbering import is_proforma_ref
        with temp_dir() as d:
            c = Counter(d)
            c.finalize("doc-a", "PI", 2026)
            c.revise("PI-2026-0001", "doc-a", "h1")
            c.cancel("PI-2026-0001")
            self.assertTrue(c.knows("PI-2026-0001"))
            self.assertTrue(c.knows("PI-2026-0001 Rev. 1"))
            self.assertFalse(c.knows("PI-2026-0002"))
            self.assertTrue(is_proforma_ref("PI-2026-0001 Rev. 1", "PI", c))  # recorded, even cancelled
            self.assertTrue(is_proforma_ref("PI-2026-0099", "PI", c))  # not recorded, but the series pattern
            self.assertTrue(is_proforma_ref("PI-2026-0099 Rev. 2", "PI", None))
            self.assertFalse(is_proforma_ref("GIB2026000000123", "PI", c))
            self.assertFalse(is_proforma_ref("XPI-2026-0001", "PI", c))
            self.assertFalse(is_proforma_ref("PI-2026-0001 Rev. x", "PI", None))

    def test_revise_rules(self):
        with temp_dir() as d:
            c = Counter(d)
            c.finalize("doc-a", "PI", 2026)
            self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h1"), "PI-2026-0001 Rev. 1")
            self.assertEqual(c.revise("PI-2026-0001 Rev. 1", "doc-a", "h2"), "PI-2026-0001 Rev. 2")
            with self.assertRaises(ValueError):
                c.revise("PI-2026-0099", "doc-a", "h1")
            c.cancel("PI-2026-0001")
            with self.assertRaises(ValueError):
                c.revise("PI-2026-0001", "doc-a", "h1")

    def test_revise_rerun_same_revision(self):
        with temp_dir() as d:
            c = Counter(d)
            c.finalize("doc-a", "PI", 2026, "h1")
            self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h2"), "PI-2026-0001 Rev. 1")
            self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h2"), "PI-2026-0001 Rev. 1")
            self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h3"), "PI-2026-0001 Rev. 2")
            self.assertEqual(Counter(d).revise("PI-2026-0001", "doc-a", "h3"), "PI-2026-0001 Rev. 2")  # stored

    def test_revise_other_doc_refused(self):
        from caravan.numbering import WrongDocument
        with temp_dir() as d:
            c = Counter(d)
            c.finalize("doc-a", "PI", 2026, "h1")
            with self.assertRaises(WrongDocument):
                c.revise("PI-2026-0001", "doc-b", "h2")
            self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h2"), "PI-2026-0001 Rev. 1")  # nothing was taken

    def test_final_after_revise(self):
        with temp_dir() as d:
            c = Counter(d)
            c.finalize("doc-a", "PI", 2026, "h1")
            c.revise("PI-2026-0001", "doc-a", "h2")
            self.assertEqual(c.finalize("doc-a", "PI", 2026, "h2"), "PI-2026-0001 Rev. 1")
            with self.assertRaises(ValueError) as cm:  # the original content is no longer the latest
                c.finalize("doc-a", "PI", 2026, "h1")
            self.assertIn("PI-2026-0001 Rev. 1", str(cm.exception))

    def test_older_file_without_revision_hashes(self):
        with temp_dir() as d:
            c = Counter(d)
            c.finalize("doc-a", "PI", 2026, "h1")
            state = io_utf8.read_json(Path(d) / "counters.json")
            state["numbers"]["PI-2026-0001"]["revision"] = 1  # a Plan 1 file: a revision, no hash for it
            io_utf8.atomic_write_json(Path(d) / "counters.json", state)
            self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h2"), "PI-2026-0001 Rev. 2")
            self.assertEqual(c.revise("PI-2026-0001", "doc-a", "h2"), "PI-2026-0001 Rev. 2")

    def test_doc_id_other_series_refused(self):
        with temp_dir() as d:
            c = Counter(d)
            self.assertEqual(c.finalize("doc-a", "QT", 2026, "h1"), "QT-2026-0001")
            for h in ("h1", "h2", None):  # the series check runs before the same-hash shortcut
                with self.assertRaises(ValueError) as cm:
                    c.finalize("doc-a", "PI", 2026, h)
                self.assertIn("QT-2026-0001", str(cm.exception))
            self.assertEqual(c.finalize("doc-b", "PI", 2026, "h1"), "PI-2026-0001")  # the series did not move

    def test_cancel_and_status(self):
        with temp_dir() as d:
            c = Counter(d)
            c.finalize("doc-a", "PI", 2026)
            self.assertEqual(c.status("PI-2026-0001"), "issued")
            self.assertEqual(c.status("PI-2026-0001 Rev. 3"), "issued")
            self.assertEqual(c.status("PI-2026-0009"), "unknown")
            with self.assertRaises(ValueError):
                c.cancel("PI-2026-0009")
            c.cancel("PI-2026-0001")
            c.cancel("PI-2026-0001")  # idempotent
            self.assertEqual(c.status("PI-2026-0001 Rev. 1"), "cancelled")


if __name__ == "__main__":
    unittest.main()
