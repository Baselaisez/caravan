"""The date-dependent tests still pass with every clock read moved a year ahead (item 0 of the touch-ups).

The child process swaps datetime.datetime and datetime.date for subclasses whose now(), utcnow() and today() run
DAYS ahead, before any caravan or test module is imported, then runs the named tests.
"""
import subprocess
import sys
import unittest
from datetime import date, timedelta

from tests.helpers import ROOT

DAYS = 365
TESTS = ["tests.test_report.MarketReportTests.test_market_report_golden",
         "tests.test_report.MarketReportTests.test_market_report_turkish",
         "tests.test_buyer.ContentTests.test_list_results_word_for_word_with_dates",
         "tests.test_golden_sourcing_chain.GoldenSourcingChainTest.test_landed_cip_total"] + [
    "tests.test_golden_global_chain.GoldenGlobalChainTest." + name  # Task 34: the whole global chain, every date given
    for name in ("test_proforma_and_landed_cip_for_both_sellers", "test_g2_terms_ageing_and_exposure",
                 "test_g3_the_export_proceeds_deadline", "test_g4_the_credit_precheck", "test_g5_the_reminder_check",
                 "test_g7_the_deal_page", "test_g1_the_zz_run_holds_no_turkish_national_words")]
CHILD = r'''
import datetime as _dt, sys, unittest
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
SHIFT = _dt.timedelta(days=int(sys.argv[1]))
_RealDT, _RealD = _dt.datetime, _dt.date

class FakeDateTime(_RealDT):
    @classmethod
    def now(cls, tz=None):
        return _RealDT.now(tz) + SHIFT

    @classmethod
    def utcnow(cls):
        return _RealDT.now(_dt.timezone.utc).replace(tzinfo=None) + SHIFT

class FakeDate(_RealD):
    @classmethod
    def today(cls):
        return cls.fromordinal((_RealD.today() + SHIFT).toordinal())

_dt.datetime, _dt.date = FakeDateTime, FakeDate
sys.path[:0] = [".", "plugins/caravan/scripts"]
print("shifted today: " + _dt.date.today().isoformat(), flush=True)
suite = unittest.defaultTestLoader.loadTestsFromNames(sys.argv[2:])
sys.exit(0 if unittest.TextTestRunner(stream=sys.stdout, verbosity=1).run(suite).wasSuccessful() else 1)
'''


class ClockShiftTest(unittest.TestCase):
    def test_date_cases_pass_a_year_ahead(self):
        r = subprocess.run([sys.executable, "-c", CHILD, str(DAYS)] + TESTS, cwd=str(ROOT), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=900)
        out = r.stdout + r.stderr
        shifted = date.today() + timedelta(days=DAYS)
        self.assertTrue(any(("shifted today: " + d.isoformat()) in out
                            for d in (shifted, shifted + timedelta(days=1))), out)  # the clock really moved
        self.assertIn("Ran %d test" % len(TESTS), out)
        self.assertEqual(r.returncode, 0, out)


if __name__ == "__main__":
    unittest.main()
