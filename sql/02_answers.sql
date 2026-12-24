-- ============================================================================
-- 02_answers.sql  |  the 12 business questions
-- Night = 00:00-03:59 IST. Since launch = on or after 28 Sep 2026 00:00 IST.
-- Tables come from 01_clean.sql. launch_orders = clean delivered orders since launch.
-- ============================================================================

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT count(*) AS delivered_orders FROM clean_orders;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked
SELECT rank() OVER (ORDER BY sum(gmv - refund_gmv) DESC) AS city_rank, city,
       round(sum(gmv - refund_gmv), 2) AS net_gmv_inr
FROM launch_orders GROUP BY city ORDER BY city_rank;

-- Q3: Share of orders since launch that are night orders (%)
SELECT round(100.0 * count(*) FILTER (WHERE band = 'Night') / count(*), 2) AS night_share_pct
FROM launch_orders;

-- Q4: Average order value (GMV) of night and of day orders since launch
SELECT band, round(avg(gmv), 2) AS aov_inr
FROM launch_orders GROUP BY band ORDER BY band DESC;

-- Q5: On-time % (delivered within the promised minutes), night and day, since launch
SELECT band, round(100.0 * avg(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END), 2) AS on_time_pct
FROM launch_orders GROUP BY band ORDER BY band DESC;

-- Q6: Contribution margin per order, night and day, since launch
-- Night store cost comes from the full store x night calendar, so empty store-nights are charged.
WITH before_store AS (
    SELECT o.band, count(*) AS orders,
           sum(c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee
               - rc.rider_cost_per_order - c.packaging_cost_per_order) AS margin_before_store
    FROM clean_orders o
    JOIN rider_cost rc ON rc.hour = o.hour
    CROSS JOIN cost_sheet c
    WHERE o.since_launch
    GROUP BY o.band
)
SELECT band,
       round((margin_before_store
              - CASE WHEN band = 'Night' THEN (SELECT sum(store_cost) FROM store_nights) ELSE 0 END)
             / orders, 2) AS margin_per_order_inr
FROM before_store ORDER BY band DESC;

-- Q7: Which city has the most negative contribution margin per night order?
WITH before_store AS (
    SELECT city, count(*) AS orders, sum(margin_before_store) AS margin_before_store
    FROM launch_orders WHERE band = 'Night' GROUP BY city
), store_cost AS (
    SELECT city, sum(store_cost) AS store_cost FROM store_nights GROUP BY city
)
SELECT city, round((margin_before_store - store_cost) / orders, 2) AS night_margin_per_order_inr
FROM before_store JOIN store_cost USING (city) ORDER BY night_margin_per_order_inr;

-- Q8: Night repeat rate: of customers with a night order since launch, % who placed 2 or more
SELECT round(100.0 * avg(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END), 2) AS night_repeat_rate_pct
FROM (SELECT customer_id, count(*) AS night_orders
      FROM launch_orders WHERE band = 'Night' GROUP BY customer_id);

-- Q9: Refund rate (refunded GMV as % of GMV), night and day, since launch
SELECT band, round(100.0 * sum(refund_gmv) / sum(gmv), 2) AS refund_rate_pct
FROM launch_orders GROUP BY band ORDER BY band DESC;

-- Q10: How many duplicate order rows were removed?
SELECT (SELECT count(*) FROM raw_orders) - (SELECT count(*) FROM dedup_orders) AS duplicate_rows_removed;

-- Q11: How many raw rows have timestamps in UTC?
SELECT count(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';

-- Q12: Experiment: night orders per assigned user in each group since launch, and the % lift
WITH per_group AS (
    SELECT a.experiment_group, count(DISTINCT a.customer_id) AS assigned_users, count(o.order_id) AS night_orders
    FROM assignment a
    LEFT JOIN launch_orders o ON o.customer_id = a.customer_id AND o.band = 'Night'
    GROUP BY a.experiment_group
), rates AS (SELECT *, night_orders / assigned_users AS per_user FROM per_group)
SELECT experiment_group, assigned_users, night_orders, round(per_user, 4) AS night_orders_per_user,
       round(100.0 * (per_user / (SELECT per_user FROM rates WHERE experiment_group = 'control') - 1), 2) AS lift_vs_control_pct
FROM rates ORDER BY experiment_group DESC;
