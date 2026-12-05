# Restaurant stock and waste check (SQL)

**For:** small restaurants, kopitiams and cafés in Malaysia that count their stock once a week and want to know where ingredients go.

**All data here is fictional.** Dishes, ingredients, prices and quantities are made up.

![Stock check, waste by reason and problem rows from the fictional sample](screenshots/report.png)

*(The picture shows the three output CSV files drawn as tables.)*

## Problem
At the end of the week the kitchen has less chicken or rice than it should. Some of it was thrown away (waste), but often nobody knows how much is simply missing: over-portioning, mistakes in the record, or loss.

## What it does
Reads 6 CSV files for one period, checks every row, loads the good rows into an SQLite database in memory and runs SQL (`schema.sql`, `report.sql`). For each ingredient:

```
expected closing = opening + purchased - used by dishes sold - wasted
variance         = counted - expected closing      (negative = MISSING)
```

Used by dishes sold = number of each dish sold × recipe quantity. Quantities are kept as thousandths and money as sen, so the SQL maths is exact.

| Input file | Columns |
|---|---|
| `ingredients.csv` | ingredient, unit, cost_per_unit_rm, opening_qty |
| `purchases.csv` | date, ingredient, qty |
| `recipes.csv` | dish, ingredient, qty_per_dish |
| `sales.csv` | date, dish, qty_sold |
| `waste.csv` | date, ingredient, qty, reason |
| `count.csv` | ingredient, counted_qty (the count at the end of the period) |

| Output file (in the output folder) | What is in it |
|---|---|
| `stock_check.csv` | Each ingredient: opening, purchased, used, wasted, expected, counted, variance, waste cost (RM), missing cost (RM), status `MISSING` / `EXTRA` / `OK` / `NOT COUNTED`; biggest missing cost first |
| `waste_by_reason.csv` | Waste entries and cost (RM) per reason |
| `problems.csv` | Rows that were skipped, with file, line and reason |

Problem rows (skipped, never a crash): date not strict `YYYY-MM-DD` (`2026-12-4`, `2026-02-30`), date outside the period, unknown ingredient, dish without a recipe, numbers like `1,200.00`, `Infinity`, `NaN`, `-5`, text or empty, dishes sold that are not whole numbers, duplicate ingredient, duplicate dish + ingredient in recipes, duplicate date + dish in sales, an ingredient counted twice. Names ignore case and extra spaces.

It reads CSV files saved by Excel, both "CSV UTF-8" (with BOM) and the older "CSV (Comma delimited)" (Windows ANSI). No extra packages are needed (only Python 3).

## How to run
```bash
python run_report.py sample_data output --from 2026-11-30 --to 2026-12-06
```
If a file is missing, empty or misses a column, or the dates are wrong, it stops with exit code 2 and a clear message, and writes nothing.

Output of the command above (real run, 2026-12-06):
```
Period 2026-11-30 to 2026-12-06: 10 ingredients, 1 problem rows
  waste cost RM 39.75, missing stock (not explained) RM 34.01, not counted 1
  MISSING     Chicken              variance     -1.8 kg   RM 22.50
  MISSING     Ikan Bilis           variance    -0.24 kg   RM 6.72
  ...
```
The 1 problem row in the sample is on purpose: a cooking oil purchase dated `2026-12-4`. Because it is skipped, the oil purchase is not counted, which you can see in the result.

## Tests
```bash
python -m unittest discover -s tests -v
```
Result on 2026-12-06: **11 tests, all passed.** Expected values were worked out by hand from `tests/fixture/` (the working is at the top of the test file): expected stock, variance, waste and missing cost for 5 ingredients, sort order, totals (waste RM 35.45, missing RM 13.93), waste by reason, 15 problem rows in 6 files, empty file, missing column, missing file, a period with no sales, bad `--from`/`--to`, and files saved as Windows ANSI and UTF-8 with BOM.

## Limits
- Recipes must be correct; if a portion is bigger in real life, it shows as MISSING.
- Waste cost per reason is rounded per entry, waste cost per ingredient is rounded on the total, so they can differ by 1 sen.
- Two purchase rows with the same date and quantity are both counted (they may be two real deliveries).
- No unit conversion: the recipe, purchase and count must use the same unit as `ingredients.csv`.
- CSV input and output only; tested only with small files.
