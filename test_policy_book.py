"""Tests for policy_book. Run: python -m unittest -v

Every date is explicit (--as-of); nothing here reads the local clock or
timezone.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import argparse
import policy_book

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, "policy_book.py")


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="policy-book-test-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.store = os.path.join(self.dir, "book.json")

    def run_cli(self, *argv):
        return subprocess.run(
            [sys.executable, CLI, "--store", self.store] + list(argv),
            capture_output=True, text=True)

    def ok(self, *argv):
        r = self.run_cli(*argv)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def seed(self):
        self.ok("init")
        self.ok("add", "Family Health", "--kind", "health", "--insurer",
                "Acme", "--number", "H-1", "--sum-insured", "500000",
                "--premium", "12,500", "--due", "2026-12-20",
                "--waiting-until", "2027-01-15")
        self.ok("add", "Bike Cover", "--kind", "motor", "--insurer",
                "Zed", "--sum-insured", "60000", "--premium", "1850.50",
                "--due", "2026-12-01")
        self.ok("add", "Term Life", "--kind", "term-life", "--insurer",
                "Acme", "--sum-insured", "10000000", "--premium", "9000",
                "--due", "2027-06-30")


class TestParsing(unittest.TestCase):
    def test_amount(self):
        self.assertEqual(policy_book.parse_amount_paise("12,500"), 1250000)
        self.assertEqual(policy_book.parse_amount_paise("1850.5"), 185050)

    def test_bad_amount(self):
        for bad in ("", "abc", "-1", "1.234"):
            with self.assertRaises(argparse.ArgumentTypeError):
                policy_book.parse_amount_paise(bad)

    def test_date(self):
        self.assertEqual(policy_book.parse_date("2026-12-20").day, 20)
        with self.assertRaises(argparse.ArgumentTypeError):
            policy_book.parse_date("20-12-2026")
        with self.assertRaises(argparse.ArgumentTypeError):
            policy_book.parse_date("2026-02-30")

    def test_fmt(self):
        self.assertEqual(policy_book.fmt_paise(185050), "1850.50")


class TestFlow(Base):
    def test_list(self):
        self.seed()
        out = self.ok("list")
        self.assertIn("#1 Family Health (health, Acme) sum insured "
                      "500000.00 premium 12500.00 due 2026-12-20", out)
        self.assertIn("#2 Bike Cover", out)

    def test_due_window_and_overdue(self):
        self.seed()
        out = self.ok("due", "--as-of", "2026-12-05", "--days", "30")
        self.assertIn("OVERDUE by 4 day(s)", out)
        self.assertIn("in 15 day(s)", out)
        self.assertNotIn("Term Life", out)
        # overdue first
        self.assertLess(out.index("Bike Cover"), out.index("Family Health"))

    def test_due_today_and_none(self):
        self.seed()
        out = self.ok("due", "--as-of", "2026-12-20", "--days", "0")
        self.assertIn("due today", out)
        out = self.ok("due", "--as-of", "2025-01-01", "--days", "10")
        self.assertIn("nothing due within 10 day(s) of 2025-01-01", out)

    def test_waiting(self):
        self.seed()
        out = self.ok("waiting", "--as-of", "2026-12-05")
        self.assertIn("ends 2027-01-15 (41 day(s) left)", out)
        out = self.ok("waiting", "--as-of", "2027-01-15")
        self.assertIn("no waiting periods running", out)

    def test_facts_and_show(self):
        self.seed()
        self.ok("fact", "1", "excluded", "pre-existing disease for 3 years",
                "--ref", "p.12 cl 4.1")
        self.ok("fact", "1", "claim-step", "intimate insurer within 48h")
        out = self.ok("show", "1")
        self.assertIn("- pre-existing disease for 3 years  [p.12 cl 4.1]",
                      out)
        self.assertIn("- intimate insurer within 48h", out)
        self.assertIn("covered:\n  (nothing written down yet)", out)
        self.assertIn("waiting period until: 2027-01-15", out)

    def test_gaps(self):
        self.seed()
        self.ok("fact", "1", "excluded", "x")
        self.ok("fact", "1", "claim-step", "y")
        out = self.ok("gaps")
        self.assertNotIn("Family Health", out)
        self.assertIn("#2 Bike Cover", out)
        self.assertIn("missing: excluded, claim-step", out)

    def test_gaps_clear(self):
        self.ok("init")
        self.ok("add", "A", "--kind", "health", "--insurer", "I",
                "--sum-insured", "1", "--premium", "1", "--due",
                "2026-01-01")
        self.ok("fact", "1", "excluded", "x")
        self.ok("fact", "1", "claim-step", "y")
        self.assertIn("every policy has", self.ok("gaps"))

    def test_paid_moves_due_and_logs(self):
        self.seed()
        self.ok("paid", "2", "--on", "2026-12-02", "--next-due", "2027-12-01")
        data = policy_book.load_store(self.store)
        p = data["policies"][1]
        self.assertEqual(p["due"], "2027-12-01")
        self.assertEqual(p["payments"],
                         [{"on": "2026-12-02", "amount_paise": 185050}])
        out = self.ok("due", "--as-of", "2026-12-05", "--days", "30")
        self.assertNotIn("Bike Cover", out)

    def test_paid_custom_amount(self):
        self.seed()
        self.ok("paid", "2", "--on", "2026-12-02", "--next-due",
                "2027-12-01", "--amount", "2000")
        data = policy_book.load_store(self.store)
        self.assertEqual(data["policies"][1]["payments"][0]["amount_paise"],
                         200000)


class TestErrors(Base):
    def test_missing_store(self):
        r = self.run_cli("list")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no policy-book store", r.stderr)

    def test_unknown_id(self):
        self.seed()
        r = self.run_cli("show", "99")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no policy with id 99", r.stderr)

    def test_due_requires_as_of(self):
        self.seed()
        self.assertEqual(self.run_cli("due").returncode, 2)

    def test_bad_date_exit_2(self):
        self.seed()
        r = self.run_cli("due", "--as-of", "05-12-2026")
        self.assertEqual(r.returncode, 2)

    def test_bad_fact_kind(self):
        self.seed()
        self.assertEqual(self.run_cli("fact", "1", "bogus", "x").returncode,
                         2)

    def test_init_refuses_overwrite(self):
        self.ok("init")
        self.assertEqual(self.run_cli("init").returncode, 1)


class TestDurability(Base):
    def test_atomic_write_leaves_no_temp(self):
        self.seed()
        self.assertEqual([f for f in os.listdir(self.dir)
                          if f.startswith(".policy-book-")], [])
        with open(self.store, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["version"],
                             policy_book.STORE_VERSION)


if __name__ == "__main__":
    unittest.main()
