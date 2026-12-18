"""Task 2: the counter lock (an exclusive-create `<file>.lock`), and the counter that uses it."""
import os
import threading
import time
import unittest

from tests.helpers import temp_dir

from caravan import numbering
from caravan.lock import FileLock, LockTimeout
from caravan.numbering import Counter


class FileLockTest(unittest.TestCase):
    def test_lock_serialises_two_threads(self):
        with temp_dir() as d:
            made, errors = [], []

            def work(tag):
                try:
                    c = Counter(d)
                    for i in range(20):
                        made.append(c.finalize("%s-%d" % (tag, i), "PI", 2026))
                except Exception as exc:  # reported below, not swallowed
                    errors.append(exc)

            threads = [threading.Thread(target=work, args=(t,)) for t in ("a", "b")]
            for t in threads:
                t.start()
            for t in threads:
                t.join(60)
            self.assertEqual(errors, [])
            self.assertEqual(len(made), 40)
            self.assertEqual(len(set(made)), 40)  # no lost update: 40 different numbers
            self.assertEqual(sorted(made), ["PI-2026-%04d" % n for n in range(1, 41)])
            self.assertFalse((d / "counters.json.lock").exists())  # released

    def test_lock_timeout(self):
        with temp_dir() as d:
            path = d / "counters.json"
            with FileLock(path):
                start = time.monotonic()
                with self.assertRaises(LockTimeout):
                    with FileLock(path, timeout=0.2):
                        pass
                self.assertLess(time.monotonic() - start, 3)
            with FileLock(path, timeout=0.2):  # free again after the first one let go
                pass

    def test_stale_lock_removed(self):
        with temp_dir() as d:
            path = d / "counters.json"
            lock_file = d / "counters.json.lock"
            lock_file.write_text("1 0", encoding="utf-8")
            old = time.time() - 300
            os.utime(str(lock_file), (old, old))
            with self.assertLogs("caravan.lock", level="WARNING"):
                with FileLock(path, timeout=0.5):
                    self.assertTrue(lock_file.exists())  # now ours
            self.assertFalse(lock_file.exists())

    def test_fresh_lock_created_after_the_age_check_is_not_removed(self):
        """Waiter B judged the old lock stale; before it acts, A took it over and made a fresh one."""
        with temp_dir() as d:
            path = d / "counters.json"
            lock_file = d / "counters.json.lock"
            lock_file.write_text("1 0", encoding="utf-8")
            old = time.time() - 300
            os.utime(str(lock_file), (old, old))
            b = FileLock(path, stale_after=120)
            real_stat = b._stat

            def stat_then_a_takes_over():
                seen = real_stat()  # B sees the stale file ...
                lock_file.unlink()  # ... A removes it and creates its own, fresh, lock
                lock_file.write_text("999 fresh, longer content", encoding="utf-8")
                return seen

            b._stat = stat_then_a_takes_over
            b._remove_if_stale()
            self.assertEqual(lock_file.read_text(encoding="utf-8"), "999 fresh, longer content")
            self.assertEqual([p.name for p in d.iterdir()], ["counters.json.lock"])  # no stale-name leftovers

    def test_write_failure_leaves_no_lock_file(self):
        from unittest import mock
        with temp_dir() as d:
            with mock.patch("caravan.lock.os.fdopen", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    with FileLock(d / "counters.json", timeout=0.2):
                        pass
            self.assertFalse((d / "counters.json.lock").exists())

    def test_fresh_lock_is_not_removed(self):
        with temp_dir() as d:
            path = d / "counters.json"
            (d / "counters.json.lock").write_text("1 0", encoding="utf-8")
            with self.assertRaises(LockTimeout):
                with FileLock(path, timeout=0.2):
                    pass

    def test_lock_released_when_the_body_raises(self):
        with temp_dir() as d:
            with self.assertRaises(KeyError):
                with FileLock(d / "counters.json"):
                    raise KeyError("x")
            self.assertFalse((d / "counters.json.lock").exists())

    def test_counter_reports_a_busy_file(self):
        with temp_dir() as d:
            c = Counter(d)
            c.finalize("doc-a", "PI", 2026)
            old, numbering.Counter.lock_timeout = numbering.Counter.lock_timeout, 0.2
            try:
                with FileLock(d / "counters.json"):
                    with self.assertRaises(LockTimeout):
                        c.finalize("doc-b", "PI", 2026)
            finally:
                numbering.Counter.lock_timeout = old


if __name__ == "__main__":
    unittest.main()
