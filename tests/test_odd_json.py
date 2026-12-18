"""Final review, Minor 5: damaged files never crash. ``buyer.assemble``, ``feasibility.build`` and ``lists status``
are fed JSON values of the wrong type at every top-level key of the files they read; each either works or stops with
the engine's own error (exit 2 with a named code), never another exception (exit 1 with a traceback)."""
import contextlib
import copy
import io
import json
import unittest
from datetime import date
from pathlib import Path

from tests.helpers import temp_dir
from tests.test_buyer import FOLDER, TODAY as BUYER_TODAY, findings, setup
from tests.test_feasibility import GOOD, MARGIN, PACKS, TODAY as FEAS_TODAY, buyer as buyer_report, load_input, market

from caravan import buyer, cli, feasibility, landed, lists, pricing
from caravan.cliutil import _Blocked

ODD = [None, True, 0, 5, -1, 1.5, "", "x", "2026-13-45", "checked x", [], [1, "a", None], {}, {"a": 1}, [{}],
       [{"x": None}], [[]], {"message": 5}]
ENGINE_ERRORS = (feasibility.FeasibilityError, landed.LandedError, pricing.QuoteError)


def variants(obj: dict):
    """(key, value, a copy of ``obj`` with ``key`` set to the odd ``value``) for every top-level key, plus the object
    with each key removed (value ``...``)."""
    for key in list(obj):
        for value in ODD:
            bad = copy.deepcopy(obj)
            bad[key] = copy.deepcopy(value)
            yield key, value, bad
        bad = copy.deepcopy(obj)
        del bad[key]
        yield key, ..., bad


class BuyerAssembleOddJson(unittest.TestCase):
    def check_file(self, d, name, base):
        path = Path(d) / "buyers" / FOLDER / name
        f = findings(d)
        for key, value, bad in variants(base):
            path.write_text(json.dumps(bad), encoding="utf-8")
            try:
                buyer.assemble(Path(d), FOLDER, f, today=date.fromisoformat(BUYER_TODAY))
            except _Blocked:
                pass
            except Exception as exc:  # noqa: BLE001 - this is the failure the test looks for
                self.fail("%s %s=%r: %s: %s" % (name, key, value, type(exc).__name__, exc))
        path.write_text(json.dumps(base), encoding="utf-8")

    def test_screen_lei_and_national_files(self):
        with temp_dir() as d:
            folder = setup(d, hit="un")
            for name in ("screen.json", "lei.json", "national.json"):
                self.check_file(d, name, json.loads((folder / name).read_text(encoding="utf-8")))

    def test_old_masak_file(self):
        """masak.json, as an earlier Caravan wrote it, is read as the checks of the list masak."""
        with temp_dir() as d:
            folder = setup(d, hit="un")
            old = json.loads((folder / "national.json").read_text(encoding="utf-8"))
            for c in old["checks"] + [old["latest"]]:
                c.pop("list", None)
            (folder / "national.json").unlink()
            self.check_file(d, "masak.json", old)

    def test_screen_list_rows(self):
        with temp_dir() as d:
            folder = setup(d, hit="un")
            screen = json.loads((folder / "screen.json").read_text(encoding="utf-8"))
            row = screen["lists"][0]
            for key, value, bad_row in variants(row):
                bad = copy.deepcopy(screen)
                bad["lists"][0] = bad_row
                (folder / "screen.json").write_text(json.dumps(bad), encoding="utf-8")
                try:
                    buyer.assemble(Path(d), FOLDER, findings(d), today=date.fromisoformat(BUYER_TODAY))
                except _Blocked:
                    pass
                except Exception as exc:  # noqa: BLE001
                    self.fail("lists[0] %s=%r: %s: %s" % (key, value, type(exc).__name__, exc))

    def test_findings_file(self):
        with temp_dir() as d:
            setup(d)
            base = json.loads(findings(d).read_text(encoding="utf-8"))
            for key, value, bad in variants(base):
                p = Path(d) / "odd-findings.json"
                p.write_text(json.dumps(bad), encoding="utf-8")
                try:
                    buyer.assemble(Path(d), FOLDER, p, today=date.fromisoformat(BUYER_TODAY))
                except _Blocked:
                    pass
                except Exception as exc:  # noqa: BLE001
                    self.fail("findings %s=%r: %s: %s" % (key, value, type(exc).__name__, exc))


class FeasibilityBuildOddJson(unittest.TestCase):
    def build(self, what, key, value, landed_input=None, mk=None, by=None, pilot=None):
        with temp_dir() as tmp:
            try:
                feasibility.build(landed_input or load_input(), "CIP", MARGIN, FEAS_TODAY, mk, by, GOOD, pilot, tmp,
                                  [PACKS])
            except ENGINE_ERRORS:
                pass
            except Exception as exc:  # noqa: BLE001
                self.fail("%s %s=%r: %s: %s" % (what, key, value, type(exc).__name__, exc))

    def test_market_screen(self):
        for key, value, bad in variants(market()):
            self.build("market", key, value, mk=bad, by=buyer_report())
        for key, value, bad in variants(market()["score"]):
            mk = market()
            mk["score"] = bad
            self.build("market.score", key, value, mk=mk)

    def test_buyer_report(self):
        for key, value, bad in variants(buyer_report()):
            self.build("buyer", key, value, mk=market(), by=bad)
        for key, value, bad in variants(buyer_report()["buyer"]):
            by = buyer_report()
            by["buyer"] = bad
            self.build("buyer.buyer", key, value, by=by)

    def test_landed_and_pilot_inputs(self):
        for key, value, bad in variants(load_input()):
            self.build("landed", key, value, landed_input=bad)
            self.build("pilot", key, value, pilot=bad)


class ListsStatusOddJson(unittest.TestCase):
    def status(self, data):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--data", str(data), "lists", "status"])
        return code, json.loads(out.getvalue()), err.getvalue()

    def test_index_top_level_keys(self):
        with temp_dir() as tmp:
            raw = tmp / "uk.xml"
            raw.write_text((Path(__file__).parent / "fixtures" / "lists" / "uk.xml").read_text(encoding="utf-8"),
                           encoding="utf-8")
            path = lists.build_index("uk", raw, tmp / "d")
            base = json.loads(path.read_text(encoding="utf-8"))
            for key, value, bad in variants(base):
                path.write_text(json.dumps(bad), encoding="utf-8")
                code, out, err = self.status(tmp / "d")
                self.assertIn(code, (0, 2), (key, value, out, err))
                self.assertNotIn("crash", out, (key, value))
                self.assertNotIn("Traceback", err, (key, value))
                if code == 2:
                    self.assertTrue(out["errors"][0]["code"].startswith("E_"), out)
            for top in ([], 5, "x", None):
                path.write_text(json.dumps(top), encoding="utf-8")
                code, out, err = self.status(tmp / "d")
                self.assertIn(code, (0, 2), (top, out, err))
                self.assertNotIn("Traceback", err, top)

    def test_unparseable_retrieved_at_is_exit_2_named(self):
        with temp_dir() as tmp:
            path = lists.build_index("uk", Path(__file__).parent / "fixtures" / "lists" / "uk.xml", tmp / "d",
                                     delete_raw=False)
            obj = json.loads(path.read_text(encoding="utf-8"))
            obj["retrieved_at"] = "yesterday"
            path.write_text(json.dumps(obj), encoding="utf-8")
            code, out, err = self.status(tmp / "d")
            self.assertEqual(code, 2, out)
            self.assertEqual(out["errors"][0]["code"], "E_LIST_INDEX_INVALID")
            self.assertNotIn("Traceback", err)
            uk = [r for r in out["lists"] if r["list"] == "uk"][0]
            self.assertEqual(uk["state"], "unreadable")


if __name__ == "__main__":
    unittest.main()
