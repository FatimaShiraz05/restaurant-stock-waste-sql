"""Restaurant stock and waste check.

Reads 6 CSV files from one folder, checks every row, loads the good rows into an
in-memory SQLite database (schema.sql) and runs report.sql. Writes CSV results.

Usage:
  python run_report.py DATA_FOLDER OUTPUT_FOLDER --from YYYY-MM-DD --to YYYY-MM-DD
"""
import argparse
import csv
import os
import re
import sqlite3
import sys
from datetime import datetime
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = {
    "ingredients": ["ingredient", "unit", "cost_per_unit_rm", "opening_qty"],
    "purchases": ["date", "ingredient", "qty"],
    "recipes": ["dish", "ingredient", "qty_per_dish"],
    "sales": ["date", "dish", "qty_sold"],
    "waste": ["date", "ingredient", "qty", "reason"],
    "count": ["ingredient", "counted_qty"],
}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
QTY_RE = re.compile(r"^\d+(\.\d{1,3})?$")      # up to 3 decimals, e.g. 1.25 kg
MONEY_RE = re.compile(r"^\d+(\.\d{1,2})?$")    # up to 2 decimals, no commas
INT_RE = re.compile(r"^\d+$")


class InputError(Exception):
    """A whole file cannot be used."""


def read_csv(folder, name):
    path = os.path.join(folder, name + ".csv")
    if not os.path.exists(path):
        raise InputError(f"{name}.csv not found in {folder}")
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")   # older Excel "CSV (Comma delimited)"
    rows = list(csv.reader(text.splitlines()))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        raise InputError(f"{name}.csv is empty")
    header = [h.strip().lower() for h in rows[0]]
    missing = [c for c in FILES[name] if c not in header]
    if missing:
        raise InputError(f"{name}.csv is missing column(s): " + ", ".join(missing))
    out = []
    for line, r in enumerate(rows[1:], start=2):
        r = r + [""] * (len(header) - len(r))
        out.append((line, {h: r[i].strip() for i, h in enumerate(header)}))
    if name in ("ingredients", "recipes", "count") and not out:
        raise InputError(f"{name}.csv has a header but no rows")
    return out


def key(text):
    return " ".join(text.lower().split())


def milli(text):
    return int(Decimal(text) * 1000)


def parse_date(text):
    if not DATE_RE.match(text):
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def load(folder, start, end):
    """Return (sqlite connection, problems list)."""
    data = {n: read_csv(folder, n) for n in FILES}
    problems = []
    db = sqlite3.connect(":memory:")
    with open(os.path.join(HERE, "schema.sql"), encoding="utf-8") as fh:
        db.executescript(fh.read())

    def bad(file, line, row, reason):
        problems.append({"file": file + ".csv", "line": line, "row": " | ".join(row.values()), "reason": reason})

    def check_date(file, line, row):
        d = parse_date(row["date"])
        if d is None:
            bad(file, line, row, f"bad date '{row['date']}' (use YYYY-MM-DD)")
        elif not start <= d <= end:
            bad(file, line, row, f"date {d} is outside the report period")
        else:
            return d
        return None

    def check_qty(file, line, row, col, rx=QTY_RE, what="a plain number with up to 3 decimals"):
        if not rx.match(row[col]):
            bad(file, line, row, f"{col} '{row[col]}' is not {what}")
            return False
        return True

    ing = {}
    for line, r in data["ingredients"]:
        k = key(r["ingredient"])
        if not k:
            bad("ingredients", line, r, "ingredient is empty")
        elif k in ing:
            bad("ingredients", line, r, "duplicate ingredient (first row kept)")
        elif not r["unit"]:
            bad("ingredients", line, r, "unit is empty")
        elif not MONEY_RE.match(r["cost_per_unit_rm"]):
            bad("ingredients", line, r, f"cost_per_unit_rm '{r['cost_per_unit_rm']}' is not a plain number with up to 2 decimals")
        elif check_qty("ingredients", line, r, "opening_qty"):
            ing[k] = r["ingredient"]
            db.execute("INSERT INTO ingredients VALUES (?,?,?,?,?)",
                       (k, r["ingredient"], r["unit"], int(Decimal(r["cost_per_unit_rm"]) * 100), milli(r["opening_qty"])))

    def known(file, line, r):
        if key(r["ingredient"]) not in ing:
            bad(file, line, r, f"unknown ingredient '{r['ingredient']}' (not in ingredients.csv)")
            return False
        return True

    for line, r in data["purchases"]:
        if check_date("purchases", line, r) and known("purchases", line, r) and check_qty("purchases", line, r, "qty"):
            db.execute("INSERT INTO purchases VALUES (?,?,?)", (r["date"], key(r["ingredient"]), milli(r["qty"])))

    dishes = set()
    for line, r in data["recipes"]:
        k = (key(r["dish"]), key(r["ingredient"]))
        if not k[0]:
            bad("recipes", line, r, "dish is empty")
        elif known("recipes", line, r) and check_qty("recipes", line, r, "qty_per_dish"):
            if db.execute("SELECT 1 FROM recipes WHERE dish=? AND ingredient=?", k).fetchone():
                bad("recipes", line, r, "duplicate dish + ingredient (first row kept)")
            else:
                db.execute("INSERT INTO recipes VALUES (?,?,?)", (*k, milli(r["qty_per_dish"])))
                dishes.add(k[0])

    for line, r in data["sales"]:
        dk = key(r["dish"])
        if not check_date("sales", line, r):
            continue
        if dk not in dishes:
            bad("sales", line, r, f"dish '{r['dish']}' has no recipe")
        elif check_qty("sales", line, r, "qty_sold", INT_RE, "a whole number"):
            if db.execute("SELECT 1 FROM sales WHERE date=? AND dish=?", (r["date"], dk)).fetchone():
                bad("sales", line, r, "duplicate date + dish (put the total in one row; first row kept)")
            else:
                db.execute("INSERT INTO sales VALUES (?,?,?)", (r["date"], dk, int(r["qty_sold"])))

    for line, r in data["waste"]:
        if check_date("waste", line, r) and known("waste", line, r) and check_qty("waste", line, r, "qty"):
            db.execute("INSERT INTO waste VALUES (?,?,?,?)",
                       (r["date"], key(r["ingredient"]), milli(r["qty"]), key(r["reason"]) or "no reason given"))

    for line, r in data["count"]:
        if known("count", line, r) and check_qty("count", line, r, "counted_qty"):
            if db.execute("SELECT 1 FROM counts WHERE ingredient=?", (key(r["ingredient"]),)).fetchone():
                bad("count", line, r, "ingredient counted twice (first row kept)")
            else:
                db.execute("INSERT INTO counts VALUES (?,?)", (key(r["ingredient"]), milli(r["counted_qty"])))
    return db, problems


def queries():
    with open(os.path.join(HERE, "report.sql"), encoding="utf-8") as fh:
        text = fh.read()
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def run(db):
    out = {}
    for name, sql in queries().items():
        cur = db.execute(sql)
        out[name] = ([d[0] for d in cur.description], cur.fetchall())
    return out


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def fmt(v):
    if isinstance(v, float):
        return f"{v:g}"
    return "" if v is None else v


def main(argv=None):
    ap = argparse.ArgumentParser(description="Restaurant stock and waste check")
    ap.add_argument("data")
    ap.add_argument("out")
    ap.add_argument("--from", dest="start", required=True, help="first day YYYY-MM-DD")
    ap.add_argument("--to", dest="end", required=True, help="last day YYYY-MM-DD (day of the stock count)")
    a = ap.parse_args(argv)
    start, end = parse_date(a.start), parse_date(a.end)
    if start is None or end is None or start > end:
        print("ERROR: --from and --to must be YYYY-MM-DD, and --from not after --to", file=sys.stderr)
        return 2
    try:
        db, problems = load(a.data, start, end)
    except InputError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    res = run(db)
    db.close()
    os.makedirs(a.out, exist_ok=True)
    h, rows = res["stock_check"]
    write_csv(os.path.join(a.out, "stock_check.csv"), h, [[fmt(v) for v in r] for r in rows])
    h2, rows2 = res["waste_by_reason"]
    write_csv(os.path.join(a.out, "waste_by_reason.csv"), h2, rows2)
    write_csv(os.path.join(a.out, "problems.csv"), ["file", "line", "row", "reason"],
              [[p["file"], p["line"], p["row"], p["reason"]] for p in problems])
    waste_rm, missing_rm, not_counted = res["totals"][1][0]
    print(f"Period {start} to {end}: {len(rows)} ingredients, {len(problems)} problem rows")
    print(f"  waste cost RM {waste_rm}, missing stock (not explained) RM {missing_rm}, not counted {not_counted}")
    for r in rows:
        if r[-1] != "OK":
            print(f"  {r[-1]:<11} {r[0]:<20} variance {fmt(r[8]) or '-':>8} {r[1]:<4} RM {r[10]}")
    print(f"Saved results in {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
