"""Tests for run_report.py. Period 2026-11-30 to 2026-12-06.

Expected answers, worked out by hand from tests/fixture:
  Dishes sold: Nasi Ayam 40 + 35 = 75, Nasi Lemak 50 + 30 = 80, Telur Dadar 20.
  Chicken: 10 + 20 - 75 x 0.25 (18.75) - waste 2 = 9.25 expected; counted 8.2 -> variance -1.05,
           missing 1.05 x RM 12.50 = 13.125 -> RM 13.13; waste 2 x 12.50 = RM 25.00
  Rice:    25 + 10 - (75 x 0.15 + 80 x 0.12 = 20.85) - 2 = 12.15; counted 11.9 -> -0.25, missing 0.25 x 3.20 = RM 0.80;
           waste 2 x 3.20 = RM 6.40
  Egg:     60 + 90 - (80 x 1 + 20 x 2 = 120) - 9 = 21; counted 21 -> OK; waste 9 x 0.45 = RM 4.05
  Cooking Oil: 5 - (75 x 0.02 + 80 x 0.01 + 20 x 0.015 = 2.6) = 2.4; not counted
  Santan: 4, counted 4.5 -> EXTRA +0.5
  Waste by reason: expired 25.00 (2 entries), burnt 6.40, dropped 2.70, no reason given 1.35; total 35.45
  Missing total 13.13 + 0.80 = 13.93
  Problems: ingredients 3, purchases 5, recipes 1, sales 4, waste 1, count 1 = 15
"""
import csv
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIXTURE = os.path.join(HERE, "fixture")
sys.path.insert(0, ROOT)
import run_report as rr  # noqa: E402

START, END = date(2026, 11, 30), date(2026, 12, 6)


def cli(data, out, *extra):
    args = list(extra) or ["--from", "2026-11-30", "--to", "2026-12-06"]
    return subprocess.run([sys.executable, os.path.join(ROOT, "run_report.py"), data, out, *args],
                          capture_output=True, text=True)


class TestFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db, cls.problems = rr.load(FIXTURE, START, END)
        cls.res = rr.run(db)
        db.close()
        h, rows = cls.res["stock_check"]
        cls.stock = {r[0]: dict(zip(h, r)) for r in rows}
        cls.order = [r[0] for r in rows]

    def test_chicken(self):
        c = self.stock["Chicken"]
        self.assertEqual((c["used_in_sales"], c["wasted"], c["expected_closing"]), (18.75, 2.0, 9.25))
        self.assertAlmostEqual(c["variance"], -1.05, places=6)
        self.assertEqual((c["missing_cost_rm"], c["waste_cost_rm"], c["status"]), ("13.13", "25.00", "MISSING"))

    def test_rice_egg_oil_santan(self):
        r = self.stock["Rice"]
        self.assertAlmostEqual(r["used_in_sales"], 20.85, places=6)
        self.assertAlmostEqual(r["expected_closing"], 12.15, places=6)
        self.assertEqual((r["missing_cost_rm"], r["waste_cost_rm"], r["status"]), ("0.80", "6.40", "MISSING"))
        e = self.stock["Egg"]
        self.assertEqual((e["expected_closing"], e["variance"], e["status"], e["waste_cost_rm"]), (21.0, 0.0, "OK", "4.05"))
        o = self.stock["Cooking Oil"]
        self.assertAlmostEqual(o["expected_closing"], 2.4, places=6)
        self.assertEqual((o["counted"], o["variance"], o["status"]), (None, None, "NOT COUNTED"))
        self.assertEqual((self.stock["Santan"]["variance"], self.stock["Santan"]["status"]), (0.5, "EXTRA"))

    def test_order_and_totals(self):
        self.assertEqual(self.order, ["Chicken", "Rice", "Cooking Oil", "Egg", "Santan"])
        self.assertEqual(self.res["totals"][1][0], ("35.45", "13.93", 1))

    def test_waste_by_reason(self):
        self.assertEqual(self.res["waste_by_reason"][1],
                         [("expired", 2, "25.00"), ("burnt", 1, "6.40"), ("dropped", 1, "2.70"), ("no reason given", 1, "1.35")])

    def test_problems(self):
        per = {}
        for p in self.problems:
            per.setdefault(p["file"], []).append((p["line"], p["reason"]))
        self.assertEqual({k: len(v) for k, v in per.items()},
                         {"ingredients.csv": 3, "purchases.csv": 5, "recipes.csv": 1, "sales.csv": 4, "waste.csv": 1, "count.csv": 1})
        text = " ".join(p["reason"] for p in self.problems)
        for part in ("duplicate ingredient", "'Infinity'", "'1,200.00'", "outside the report period", "bad date '2026-12-4'",
                     "unknown ingredient 'Onion'", "'NaN'", "'-5'", "duplicate dish + ingredient", "duplicate date + dish",
                     "has no recipe", "'2.5' is not a whole number", "bad date '2026-02-30'", "'abc'", "counted twice"):
            self.assertIn(part, text)


class TestFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.data = os.path.join(self.tmp, "data")
        shutil.copytree(FIXTURE, self.data)
        self.out = os.path.join(self.tmp, "out")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def put(self, name, text, enc="utf-8"):
        with open(os.path.join(self.data, name), "w", encoding=enc, newline="") as f:
            f.write(text)

    def test_cli_writes_csv(self):
        r = cli(self.data, self.out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("waste cost RM 35.45, missing stock (not explained) RM 13.93, not counted 1", r.stdout)
        with open(os.path.join(self.out, "stock_check.csv"), encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[1][0], "Chicken")
        self.assertEqual(rows[1][8], "-1.05")
        with open(os.path.join(self.out, "problems.csv"), encoding="utf-8") as fh:
            self.assertEqual(len(list(csv.reader(fh))), 16)

    def test_empty_file(self):
        self.put("count.csv", "")
        r = cli(self.data, self.out)
        self.assertEqual(r.returncode, 2)
        self.assertIn("count.csv is empty", r.stderr)
        self.assertFalse(os.path.exists(self.out))

    def test_missing_column_and_file(self):
        self.put("waste.csv", "date,ingredient,qty\n")
        r = cli(self.data, self.out)
        self.assertEqual(r.returncode, 2)
        self.assertIn("reason", r.stderr)
        os.remove(os.path.join(self.data, "sales.csv"))
        self.assertIn("sales.csv not found", cli(self.data, self.out).stderr)

    def test_no_sales_is_allowed(self):
        self.put("sales.csv", "date,dish,qty_sold\n")
        db, _ = rr.load(self.data, START, END)
        rows = {r[0]: r for r in rr.run(db)["stock_check"][1]}
        db.close()
        self.assertEqual(rows["Chicken"][6], 28.0)   # 10 + 20 - 0 - 2

    def test_bad_period(self):
        self.assertEqual(cli(self.data, self.out, "--from", "2026-12-6", "--to", "2026-12-06").returncode, 2)
        self.assertEqual(cli(self.data, self.out, "--from", "2026-12-07", "--to", "2026-12-06").returncode, 2)

    def test_ansi_and_bom(self):
        for enc in ("cp1252", "utf-8-sig"):
            self.put("ingredients.csv", " Ingredient ,UNIT,cost_per_unit_rm,opening_qty\nCrème,l,9.00,2\n", enc)
            self.put("purchases.csv", "date,ingredient,qty\n2026-12-01,crème,1\n", enc)
            self.put("recipes.csv", "dish,ingredient,qty_per_dish\nKek,Crème,0.1\n", enc)
            self.put("sales.csv", "date,dish,qty_sold\n2026-12-02,Kek,5\n", enc)
            self.put("waste.csv", "date,ingredient,qty,reason\n", enc)
            self.put("count.csv", "ingredient,counted_qty\nCrème,2.5\n", enc)
            db, problems = rr.load(self.data, START, END)
            row = rr.run(db)["stock_check"][1][0]
            db.close()
            self.assertEqual(problems, [], enc)
            self.assertEqual((row[0], row[6], row[-1]), ("Crème", 2.5, "OK"))


if __name__ == "__main__":
    unittest.main()
