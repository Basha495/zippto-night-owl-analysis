-- Zippto Night Owl: verified SQL queries for all 12 business questions.
-- Verified via `python verify_sql.py` using SQLite (stdlib) against clean_orders_all,
-- launch_orders, raw_orders, and assignment tables.

-- Q1: Delivered orders after cleaning (all 16 weeks)
SELECT COUNT(DISTINCT order_id) AS delivered_orders_all_16w
FROM clean_orders_all
WHERE status = 'DELIVERED' AND is_test = 0;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked
-- Note: refund is stored as negative INR linked from *-R refund rows.
SELECT city_clean,
       ROUND(SUM(gmv) + SUM(refund), 2) AS net_gmv_inr
FROM launch_orders
GROUP BY city_clean
ORDER BY net_gmv_inr DESC;

-- Q3: Share of orders since launch that are night orders (%)
SELECT ROUND(100.0 * SUM(CASE WHEN band = 'Night' THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM launch_orders;

-- Q4: Average order value (GMV) of night and day orders since launch
SELECT band,
       ROUND(AVG(gmv), 2) AS aov_inr
FROM launch_orders
GROUP BY band
ORDER BY band DESC;

-- Q5: On-time % (delivered_minutes <= promised_minutes) by band since launch
SELECT band,
       ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM launch_orders
GROUP BY band
ORDER BY band DESC;

-- Q6: Contribution margin per order by band since launch
SELECT band,
       ROUND(AVG(net_revenue - rider_cost - packaging - store_cost), 2) AS margin_per_order_inr
FROM launch_orders
GROUP BY band
ORDER BY band DESC;

-- Q7: City with the most negative contribution margin per night order
SELECT city_clean,
       ROUND(AVG(margin), 2) AS night_margin_per_order_inr
FROM launch_orders
WHERE band = 'Night'
GROUP BY city_clean
ORDER BY night_margin_per_order_inr ASC
LIMIT 1;

-- Q8: Night repeat rate (% of night buyers with >= 2 night orders since launch)
SELECT ROUND(100.0 * AVG(CASE WHEN night_cnt >= 2 THEN 1.0 ELSE 0.0 END), 2) AS night_repeat_rate_pct
FROM (
    SELECT customer_id, COUNT(*) AS night_cnt
    FROM launch_orders
    WHERE band = 'Night'
    GROUP BY customer_id
);

-- Q9: Refund rate (refunded GMV as % of GMV) by band since launch
SELECT band,
       ROUND(-100.0 * SUM(refund) / SUM(gmv), 2) AS refund_rate_pct
FROM launch_orders
GROUP BY band
ORDER BY band DESC;

-- Q10: Duplicate order rows removed
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;

-- Q11: Raw rows with timestamps in UTC
SELECT COUNT(*) AS raw_utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z';

-- Q12: Experiment — night orders per assigned user and % lift
SELECT a.experiment_group,
       COUNT(DISTINCT a.customer_id) AS assigned_users,
       SUM(CASE WHEN l.band = 'Night' THEN 1 ELSE 0 END) AS night_orders,
       ROUND(1.0 * SUM(CASE WHEN l.band = 'Night' THEN 1 ELSE 0 END) / COUNT(DISTINCT a.customer_id), 6) AS night_orders_per_user
FROM assignment a
LEFT JOIN launch_orders l
  ON a.customer_id = l.customer_id
 AND l.band = 'Night'
GROUP BY a.experiment_group
ORDER BY night_orders_per_user DESC;
