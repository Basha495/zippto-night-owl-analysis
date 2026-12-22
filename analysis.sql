-- Run against cleaned_orders.csv imported as launch_orders (DuckDB syntax).
-- Results use IST-normalized timestamps, canonical cities, delivered non-test rows.
-- Refunds are attached to their parent order as refund (negative INR).
SELECT COUNT(DISTINCT order_id) FROM launch_orders;
SELECT city_clean, SUM(gmv)+SUM(refund) AS net_gmv
FROM launch_orders GROUP BY 1 ORDER BY 2 DESC;
SELECT 100.0*COUNT(*) FILTER (WHERE band='Night')/COUNT(*) AS night_share_pct
FROM launch_orders;
SELECT band, AVG(gmv) AS aov,
       100.0*AVG(CASE WHEN delivered_minutes<=promised_minutes THEN 1 ELSE 0 END) AS on_time_pct,
       -100.0*SUM(refund)/SUM(gmv) AS refund_rate_pct,
       AVG(net_revenue-rider_cost-packaging-store_cost) AS margin_per_order
FROM launch_orders GROUP BY band;
SELECT city_clean, AVG(margin) AS night_margin_per_order
FROM launch_orders WHERE band='Night' GROUP BY 1 ORDER BY 2;
SELECT 100.0*AVG(CASE WHEN n>=2 THEN 1 ELSE 0 END) AS repeat_rate_pct
FROM (SELECT customer_id, COUNT(*) n FROM launch_orders WHERE band='Night' GROUP BY 1);
SELECT experiment_group, COUNT(DISTINCT customer_id) assigned_users,
       COUNT(*) FILTER (WHERE band='Night') AS night_orders,
       1.0*COUNT(*) FILTER (WHERE band='Night')/COUNT(DISTINCT customer_id) AS night_orders_per_user
FROM assignment LEFT JOIN launch_orders USING(customer_id) GROUP BY 1;
