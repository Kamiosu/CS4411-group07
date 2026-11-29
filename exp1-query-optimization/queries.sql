-- Experiment 1 workload. The runner reads the statements between the
-- "-- name:" markers. Each one is run with EXPLAIN FORMAT=JSON (estimate),
-- ANALYZE FORMAT=JSON (actual) and timed separately.

-- name: Q1  non-indexed equality on a rare value (0.1% of rows)
SELECT COUNT(*) FROM orders WHERE channel = 'phone';

-- name: Q2  non-indexed range on a long-tailed column
SELECT COUNT(*) FROM orders WHERE amount > 1000;

-- name: Q3a  indexed equality, rare value (0.2%)
SELECT SUM(amount) FROM orders WHERE status = 'cancelled';

-- name: Q3b  indexed equality, common value (90%)
SELECT SUM(amount) FROM orders WHERE status = 'delivered';

-- name: Q4  join whose best order depends on two non-indexed predicates
SELECT c.region, COUNT(*), SUM(o.amount)
FROM customers c JOIN orders o ON o.customer_id = c.id
WHERE c.tier = 'standard' AND o.channel = 'phone'
GROUP BY c.region;

-- name: Q5  join filtered on a rare customer tier (0.5%) and a date range
SELECT COUNT(*), SUM(o.amount)
FROM customers c JOIN orders o ON o.customer_id = c.id
WHERE c.tier = 'platinum' AND o.order_date >= '2025-01-01';
