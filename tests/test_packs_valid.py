"""Every pack shipped under plugins/caravan/packs must pass validate_pack (none yet is fine)."""
import copy
import json
import shutil
import unittest
from pathlib import Path

from tests.helpers import ROOT, temp_dir

from caravan import packs

PACKS = ROOT / "plugins" / "caravan" / "packs"


class ShippedPacksTest(unittest.TestCase):
    def test_every_pack_is_valid(self):
        folders = sorted(p for p in PACKS.iterdir() if p.is_dir()) if PACKS.is_dir() else []
        for folder in folders:
            with self.subTest(folder.name):
                self.assertEqual(packs.validate_pack(folder), [])


FIXTURE = ROOT / "tests" / "fixtures" / "packs" / "zz"
BANDED = {"name": "Band fee", "kind": "banded", "basis": "customs_value", "band_currency": "USD",
          "bands": [{"from": "0", "to": "100", "amount": "1"}, {"from": "100", "to": None, "amount": "2"}],
          "currency": "USD", "unit": None, "source": "Test source", "checked_on": "2026-11-01"}


def messages(folder):
    issues = packs.validate_pack(folder)
    assert all(i.code == "E_PACK_INVALID" for i in issues), issues
    return [i.message for i in issues]


class PackAuthorChecksTest(unittest.TestCase):
    """A hand-written pack with a slip in it gives E_PACK_INVALID naming the cell, never a crash."""

    def _pack(self, tmp):
        dest = Path(tmp) / "zz"
        shutil.copytree(str(FIXTURE), str(dest))
        return dest

    def _fee(self, tmp, **changes):
        dest = self._pack(tmp)
        path = dest / "fees.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        fee = copy.deepcopy(BANDED)
        fee.update(changes)
        data["fees"].append(fee)
        path.write_text(json.dumps(data), encoding="utf-8")
        return dest

    def test_pack_author_checks(self):
        with temp_dir() as tmp:
            self.assertEqual(packs.validate_pack(self._pack(tmp / "ok")), [])
        with temp_dir() as tmp:  # an unhashable unit
            msgs = messages(self._fee(tmp, currency=None, unit=["BRV"]))
            self.assertEqual(len(msgs), 1)
            self.assertIn("Band fee", msgs[0])
            self.assertIn("unit", msgs[0])
        with temp_dir() as tmp:  # min above max
            dest = self._pack(tmp)
            path = dest / "fees.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["fees"][0].update(currency="USD", min="5", max="2")
            path.write_text(json.dumps(data), encoding="utf-8")
            msgs = messages(dest)
            self.assertEqual(len(msgs), 1)
            self.assertIn("Test percent fee", msgs[0])
            self.assertIn("min", msgs[0])
        with temp_dir() as tmp:  # a band's limit that is not a whole-or-decimal number is already refused;
            msgs = messages(self._fee(tmp, bands=[{"from": "0", "to": "1e", "amount": "1"}]))  # a bad cell
            self.assertIn("band 1 to", msgs[0])
        with temp_dir() as tmp:  # a non-integer where an integer is required: a rates.csv code, a codes.csv code
            dest = self._pack(tmp)
            with open(dest / "rates.csv", "a", encoding="utf-8", newline="") as f:
                f.write("duty,6302.5,standard,2026-01-01,,10,,,,Test source A,2026-11-01,\n")
            msgs = messages(dest)
            self.assertEqual(len(msgs), 1)
            self.assertIn("rates.csv line", msgs[0])
            self.assertIn("6302.5", msgs[0])
        with temp_dir() as tmp:
            dest = self._pack(tmp)
            with open(dest / "codes.csv", "a", encoding="utf-8", newline="") as f:
                f.write("6302.5,Linen\n")
            msgs = messages(dest)
            self.assertEqual(len(msgs), 1)
            self.assertIn("codes.csv line", msgs[0])
        with temp_dir() as tmp:  # a blank line in codes.csv
            dest = self._pack(tmp)
            with open(dest / "codes.csv", "a", encoding="utf-8", newline="") as f:
                f.write("\n")
            msgs = messages(dest)
            self.assertEqual(len(msgs), 1)
            self.assertIn("codes.csv line", msgs[0])


if __name__ == "__main__":
    unittest.main()
