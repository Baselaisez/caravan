import os
import subprocess
import sys
import unittest

from tests.helpers import ROOT, temp_dir
from tools.clean_scan import credential_hits, fold, scan_text

SCRIPT = ROOT / "tools" / "clean_scan.py"


DENY_VARS = ("CARAVAN_DENYLIST", "KERVAN_DENYLIST")


def run_scan(cwd, env_extra=None, drop=(), args=()):
    # Both deny-list names are dropped from the inherited env so a test sees only what it sets.
    env = {k: v for k, v in os.environ.items() if k not in drop and k not in DENY_VARS}
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], cwd=str(cwd), env=env,
        capture_output=True, text=True, encoding="utf-8",
    )


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True)


class CleanScanTests(unittest.TestCase):
    def test_fold_turkish_and_case(self):
        self.assertEqual(fold("ACME GİZLİ Şirket"), fold("acme gizli sirket"))

    def test_scan_text_finds_folded_term(self):
        self.assertEqual(
            scan_text("Kontak: ACME GİZLİ Ticaret A.Ş.", ["acme gizli ticaret"]),
            ["acme gizli ticaret"])

    def test_scan_text_clean(self):
        self.assertEqual(scan_text("Kurmaca Ev Tekstili", ["acme gizli ticaret"]), [])

    def test_credential_shapes(self):
        fake = "sk-" + "a" * 24  # built at run time, so this file itself stays clean
        self.assertTrue(credential_hits("key = " + fake))
        self.assertTrue(credential_hits("Authorization: Bearer " + "b" * 32))
        self.assertEqual(credential_hits("IBAN TR24 0000 0000 0000 0000 0123 45"), [])

    def test_cli_fails_closed_without_denylist(self):
        with temp_dir() as d:
            proc = run_scan(d)
        self.assertEqual(proc.returncode, 3)

    def _planted_repo(self, d):
        repo = d / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        (repo / "a.txt").write_text("Merhaba Acme Gizli Ticaret\n", encoding="utf-8")
        git(repo, "add", "a.txt")
        deny = d / "deny.txt"
        deny.write_text("acme gizli ticaret\n", encoding="utf-8")
        return repo, deny

    def test_cli_falls_back_to_the_old_denylist_name(self):
        # The project was renamed from Kervan; a machine that still sets KERVAN_DENYLIST keeps working.
        with temp_dir() as d:
            repo, deny = self._planted_repo(d)
            proc = run_scan(repo, env_extra={"KERVAN_DENYLIST": str(deny)})
        self.assertEqual(proc.returncode, 1)
        self.assertIn("a.txt:1: deny-term #1", proc.stdout)

    def test_cli_new_denylist_name_wins(self):
        with temp_dir() as d:
            repo, deny = self._planted_repo(d)
            proc = run_scan(repo, env_extra={"CARAVAN_DENYLIST": str(deny),
                                             "KERVAN_DENYLIST": str(d / "missing.txt")})
            self.assertEqual(proc.returncode, 1)
            proc = run_scan(repo, env_extra={"CARAVAN_DENYLIST": str(d / "missing.txt"),
                                             "KERVAN_DENYLIST": str(deny)})
        self.assertEqual(proc.returncode, 3)  # a set but broken new name fails closed, never falls back

    def test_cli_reports_planted_term(self):
        with temp_dir() as d:
            repo = d / "repo"
            repo.mkdir()
            git(repo, "init", "-q")
            (repo / "a.txt").write_text("Merhaba Acme Gizli Ticaret\n", encoding="utf-8")
            git(repo, "add", "a.txt")
            deny = d / "deny.txt"
            deny.write_text("# comment\nacme gizli ticaret\n", encoding="utf-8")
            proc = run_scan(repo, env_extra={"CARAVAN_DENYLIST": str(deny)})
        self.assertEqual(proc.returncode, 1)
        self.assertIn("a.txt:1: deny-term #1", proc.stdout)
        self.assertNotIn("acme gizli ticaret", proc.stdout.lower())

    def _staged_repo(self, d, committed_text, index_text, worktree_text):
        repo = d / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        (repo / "a.txt").write_text(committed_text, encoding="utf-8")
        git(repo, "add", "a.txt")
        (repo / "a.txt").write_text(index_text, encoding="utf-8")
        git(repo, "add", "a.txt")
        (repo / "a.txt").write_text(worktree_text, encoding="utf-8")
        deny = d / "deny.txt"
        deny.write_text("# c\n\nsomething else\nacme gizli ticaret\n", encoding="utf-8")
        return repo, deny

    def test_staged_flags_dirty_index(self):
        with temp_dir() as d:
            repo, deny = self._staged_repo(d, "temiz\n", "Acme Gizli Ticaret\n", "Acme Gizli Ticaret\n")
            proc = run_scan(repo, env_extra={"CARAVAN_DENYLIST": str(deny)}, args=("--staged",))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("a.txt:1: deny-term #2", proc.stdout)
        self.assertNotIn("acme gizli ticaret", proc.stdout.lower())

    def test_staged_reads_index_not_worktree(self):
        with temp_dir() as d:
            repo, deny = self._staged_repo(d, "temiz\n", "Acme Gizli Ticaret\n", "temiz\n")
            proc = run_scan(repo, env_extra={"CARAVAN_DENYLIST": str(deny)}, args=("--staged",))
        self.assertEqual(proc.returncode, 1)

    def test_staged_clean_index_passes(self):
        with temp_dir() as d:
            repo, deny = self._staged_repo(d, "x\n", "temiz\n", "Acme Gizli Ticaret\n")
            proc = run_scan(repo, env_extra={"CARAVAN_DENYLIST": str(deny)}, args=("--staged",))
        self.assertEqual(proc.returncode, 0)

    def test_cli_fails_closed_on_empty_denylist(self):
        with temp_dir() as d:
            deny = d / "deny.txt"
            deny.write_text("# only a comment\n\n", encoding="utf-8")
            proc = run_scan(d, env_extra={"CARAVAN_DENYLIST": str(deny)})
        self.assertEqual(proc.returncode, 3)

if __name__ == "__main__":
    unittest.main()
