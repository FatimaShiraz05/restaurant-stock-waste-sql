-- name: stock_check
-- expected closing = opening + purchased - used by dishes sold - wasted
-- variance = counted - expected (negative = stock missing that nobody explained)
WITH p AS (SELECT ingredient, SUM(qty_m) AS q FROM purchases GROUP BY ingredient),
     u AS (SELECT r.ingredient, SUM(s.qty_sold * r.qty_m) AS q
           FROM sales s JOIN recipes r ON r.dish = s.dish GROUP BY r.ingredient),
     w AS (SELECT ingredient, SUM(qty_m) AS q FROM waste GROUP BY ingredient),
     base AS (
       SELECT i.ingredient, i.label, i.unit, i.cost_sen, i.opening_m,
              COALESCE(p.q, 0) AS purchased_m, COALESCE(u.q, 0) AS used_m, COALESCE(w.q, 0) AS wasted_m,
              i.opening_m + COALESCE(p.q, 0) - COALESCE(u.q, 0) - COALESCE(w.q, 0) AS expected_m,
              c.counted_m
       FROM ingredients i
       LEFT JOIN p ON p.ingredient = i.ingredient
       LEFT JOIN u ON u.ingredient = i.ingredient
       LEFT JOIN w ON w.ingredient = i.ingredient
       LEFT JOIN counts c ON c.ingredient = i.ingredient)
SELECT label AS ingredient, unit,
       opening_m / 1000.0 AS opening, purchased_m / 1000.0 AS purchased, used_m / 1000.0 AS used_in_sales,
       wasted_m / 1000.0 AS wasted, expected_m / 1000.0 AS expected_closing, counted_m / 1000.0 AS counted,
       CASE WHEN counted_m IS NULL THEN NULL ELSE (counted_m - expected_m) / 1000.0 END AS variance,
       printf('%.2f', ROUND(wasted_m * cost_sen / 1000.0) / 100.0) AS waste_cost_rm,
       printf('%.2f', CASE WHEN counted_m < expected_m
                           THEN ROUND((expected_m - counted_m) * cost_sen / 1000.0) / 100.0 ELSE 0 END) AS missing_cost_rm,
       CASE WHEN counted_m IS NULL THEN 'NOT COUNTED'
            WHEN counted_m < expected_m THEN 'MISSING'
            WHEN counted_m > expected_m THEN 'EXTRA'
            ELSE 'OK' END AS status
FROM base
ORDER BY CASE WHEN counted_m < expected_m THEN (expected_m - counted_m) * cost_sen ELSE 0 END DESC, label;

-- name: waste_by_reason
SELECT w.reason,
       COUNT(*) AS entries,
       printf('%.2f', SUM(ROUND(w.qty_m * i.cost_sen / 1000.0)) / 100.0) AS waste_cost_rm
FROM waste w JOIN ingredients i ON i.ingredient = w.ingredient
GROUP BY w.reason
ORDER BY SUM(ROUND(w.qty_m * i.cost_sen / 1000.0)) DESC, w.reason;

-- name: totals
SELECT printf('%.2f', COALESCE((SELECT SUM(ROUND(w.qty_m * i.cost_sen / 1000.0))
                                FROM waste w JOIN ingredients i ON i.ingredient = w.ingredient), 0) / 100.0) AS waste_cost_rm,
       printf('%.2f', COALESCE((SELECT SUM(ROUND((x.expected_m - x.counted_m) * x.cost_sen / 1000.0))
                                FROM (SELECT i.cost_sen, c.counted_m,
                                             i.opening_m + COALESCE((SELECT SUM(qty_m) FROM purchases p WHERE p.ingredient = i.ingredient), 0)
                                             - COALESCE((SELECT SUM(s.qty_sold * r.qty_m) FROM sales s JOIN recipes r ON r.dish = s.dish
                                                         WHERE r.ingredient = i.ingredient), 0)
                                             - COALESCE((SELECT SUM(qty_m) FROM waste w WHERE w.ingredient = i.ingredient), 0) AS expected_m
                                      FROM ingredients i JOIN counts c ON c.ingredient = i.ingredient) x
                                WHERE x.counted_m < x.expected_m), 0) / 100.0) AS missing_cost_rm,
       (SELECT COUNT(*) FROM ingredients i LEFT JOIN counts c ON c.ingredient = i.ingredient WHERE c.ingredient IS NULL) AS not_counted;
