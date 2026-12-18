"""Task 19, G15: the pack-builder skill's engine path. A new origin pack passes `pack check` with every origin key
`to_confirm`; a value given without a source and without a status is refused."""
import contextlib
import io
import json
import unittest

from tests.helpers import temp_dir

from caravan import cli

ORIGIN_KEYS = ("origin_documents", "cisg", "export_proceeds_deadline", "vat_refund", "incentives", "export_control")


def run_cli(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli.main([str(a) for a in argv])
    return code, json.loads(buf.getvalue())


class PackBuilderPath(unittest.TestCase):
    def test_new_origin_pack_then_a_bare_value(self):
        with temp_dir() as tmp:
            data = tmp / "caravan-data"
            data.mkdir()
            code, out = run_cli("pack", "new", "ke", "--roles", "origin", "--today", "2026-12-17", "--data", data)
            self.assertEqual(code, 0, out)
            code, out = run_cli("pack", "check", "ke", "--data", data)
            self.assertEqual(code, 0, out)
            code, out = run_cli("pack", "status", "ke", "--today", "2026-12-17", "--data", data)
            self.assertEqual(code, 0, out)
            listed = json.dumps(out["to_confirm"], ensure_ascii=False)
            for key in ORIGIN_KEYS:
                self.assertIn(key, listed, key)
            self.assertEqual(out["counts"]["confirmed"], 0, out)
            # a value with no source and no status is not accepted
            path = data / "packs" / "ke" / "texts.json"
            texts = json.loads(path.read_text(encoding="utf-8"))
            texts["export_proceeds_deadline"] = {"value": "180", "counted_from": "export_date", "text": {"en": "x"}}
            path.write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
            code, out = run_cli("pack", "check", "ke", "--data", data)
            self.assertEqual(code, 2, out)
            self.assertIn("E_PACK_INVALID", json.dumps(out))


if __name__ == "__main__":
    unittest.main()
