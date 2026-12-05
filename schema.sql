-- Quantities are stored as whole thousandths of a unit (qty_m: 1.5 kg = 1500) and money as sen,
-- so the SQL maths is exact. Names are stored as lower-case keys.
CREATE TABLE ingredients (
  ingredient  TEXT PRIMARY KEY,   -- key (lower case)
  label       TEXT NOT NULL,      -- name as typed in ingredients.csv
  unit        TEXT NOT NULL,
  cost_sen    INTEGER NOT NULL CHECK (cost_sen >= 0),   -- cost of 1 unit in sen
  opening_m   INTEGER NOT NULL CHECK (opening_m >= 0)
);
CREATE TABLE purchases (date TEXT NOT NULL, ingredient TEXT NOT NULL REFERENCES ingredients, qty_m INTEGER NOT NULL CHECK (qty_m >= 0));
CREATE TABLE recipes   (dish TEXT NOT NULL, ingredient TEXT NOT NULL REFERENCES ingredients, qty_m INTEGER NOT NULL CHECK (qty_m >= 0),
                        PRIMARY KEY (dish, ingredient));
CREATE TABLE sales     (date TEXT NOT NULL, dish TEXT NOT NULL, qty_sold INTEGER NOT NULL CHECK (qty_sold >= 0),
                        PRIMARY KEY (date, dish));
CREATE TABLE waste     (date TEXT NOT NULL, ingredient TEXT NOT NULL REFERENCES ingredients, qty_m INTEGER NOT NULL CHECK (qty_m >= 0),
                        reason TEXT NOT NULL);
CREATE TABLE counts    (ingredient TEXT PRIMARY KEY REFERENCES ingredients, counted_m INTEGER NOT NULL CHECK (counted_m >= 0));
