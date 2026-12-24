-- ============================================================================
-- 01_clean.sql  |  raw CSVs -> clean tables, entirely in SQL (DuckDB)
-- Run by pipeline.py. Every later query reads the tables created here.
-- ============================================================================

-- Raw tables. Everything is read as text first so nothing is silently coerced.
CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv('data/orders.csv', header = true, all_varchar = true);
CREATE OR REPLACE TABLE customers  AS SELECT * FROM read_csv('data/customers.csv',  header = true);
CREATE OR REPLACE TABLE stores     AS SELECT * FROM read_csv('data/stores.csv',     header = true);
CREATE OR REPLACE TABLE riders     AS SELECT * FROM read_csv('data/riders.csv',     header = true);
CREATE OR REPLACE TABLE assignment AS SELECT * FROM read_csv('data/experiment_assignment.csv', header = true);
CREATE OR REPLACE TABLE rider_cost AS SELECT * FROM read_csv('data/cost_rider_by_hour.csv',    header = true);
CREATE OR REPLACE TABLE cost_sheet AS SELECT * FROM read_json('data/cost_sheet.json');

-- 1. Type the columns, put every timestamp in IST, map 13 city spellings to 4.
--    'Z' suffix = UTC (all from legacy_pos), so add 5h30m. No suffix = already IST (app).
CREATE OR REPLACE TABLE typed_orders AS
SELECT
    order_id, customer_id, store_id, rider_id, source_system, status,
    city AS raw_city,
    created_at AS raw_created_at,
    created_at LIKE '%Z' AS was_utc,
    CASE WHEN created_at LIKE '%Z'
         THEN CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL 330 MINUTE
         ELSE CAST(created_at AS TIMESTAMP)
    END AS ts_ist,
    CASE lower(trim(city))
         WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
         WHEN 'mumbai'    THEN 'Mumbai'    WHEN 'bombay'    THEN 'Mumbai'
         WHEN 'gurugram'  THEN 'Gurugram'  WHEN 'gurgaon'   THEN 'Gurugram'
         WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd'       THEN 'Hyderabad'
    END AS city,                                  -- NULL if a new spelling appears; tests fail on NULL
    CAST(gmv AS DECIMAL(12,2))          AS gmv,
    CAST(discount AS DECIMAL(12,2))     AS discount,
    CAST(delivery_fee AS DECIMAL(12,2)) AS delivery_fee,
    nullif(promo_code, '')              AS promo_code,
    CAST(promised_minutes AS DOUBLE)    AS promised_minutes,
    CAST(nullif(delivered_minutes, '') AS DOUBLE) AS delivered_minutes,
    lower(is_test) = 'true'             AS is_test
FROM raw_orders;

-- 2. One row per order_id. Copies agree on every business field once time and
--    city are normalised (tested), so which copy survives does not matter.
CREATE OR REPLACE TABLE dedup_orders AS
SELECT * FROM typed_orders
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY source_system, raw_created_at, raw_city) = 1;

-- 3. Refunds are separate negative rows ('<order_id>-R', stamped 6h after the
--    order). Attach them to the parent so they count in the parent's hour.
CREATE OR REPLACE TABLE refunds AS
SELECT regexp_replace(order_id, '-R$', '') AS order_id, -sum(gmv) AS refund_gmv
FROM dedup_orders
WHERE status = 'REFUNDED' AND NOT is_test
GROUP BY 1;

-- 4. Clean delivered orders, all 16 weeks. week 1 starts 3 Aug; launch is week 9.
CREATE OR REPLACE TABLE clean_orders AS
SELECT
    o.order_id, o.customer_id, o.store_id, o.rider_id, o.city, o.ts_ist,
    CAST(o.ts_ist AS DATE)                                       AS order_date,
    CAST(hour(o.ts_ist) AS INTEGER)                              AS hour,
    CASE WHEN hour(o.ts_ist) < 4 THEN 'Night' ELSE 'Day' END     AS band,
    CASE WHEN hour(o.ts_ist) < 2  THEN '00-02 Night'
         WHEN hour(o.ts_ist) < 4  THEN '02-04 Night'
         WHEN hour(o.ts_ist) < 12 THEN '06-12 Morning'           -- no orders exist 04:00-05:59
         WHEN hour(o.ts_ist) < 17 THEN '12-17 Afternoon'
         WHEN hour(o.ts_ist) < 22 THEN '17-22 Evening'
         ELSE '22-24 Late evening' END                           AS hour_band,
    CAST(floor(date_diff('day', DATE '2026-08-03', CAST(o.ts_ist AS DATE)) / 7) + 1 AS INTEGER) AS week,
    o.ts_ist >= TIMESTAMP '2026-09-28 00:00:00'                  AS since_launch,
    a.experiment_group,
    o.gmv, o.discount, o.delivery_fee, o.promo_code,
    coalesce(r.refund_gmv, 0)                                    AS refund_gmv,
    o.promised_minutes, o.delivered_minutes, o.was_utc
FROM dedup_orders o
LEFT JOIN refunds r    USING (order_id)
LEFT JOIN assignment a USING (customer_id)
WHERE o.status = 'DELIVERED' AND NOT o.is_test;

-- 5. Night store cost: a full store x night calendar, so a store-night with no
--    orders still costs Rs 2,300 (there happen to be none).
CREATE OR REPLACE TABLE store_nights AS
SELECT s.store_id, s.city, CAST(d.night AS DATE) AS night,
       c.night_store_cost_per_store_per_night_inr AS store_cost,
       count(o.order_id) AS orders
FROM stores s
CROSS JOIN generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS d(night)
CROSS JOIN cost_sheet c
LEFT JOIN clean_orders o
       ON o.store_id = s.store_id AND o.order_date = CAST(d.night AS DATE)
      AND o.band = 'Night' AND o.since_launch
WHERE s.night_enabled
GROUP BY ALL;

-- 6. Contribution margin per order, following the cost sheet:
--    net revenue = 22% x (GMV - discount) + delivery fee
--    margin      = net revenue - rider - packaging - share of that store-night's cost
CREATE OR REPLACE TABLE order_economics AS
SELECT
    o.*,
    c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee        AS net_revenue,
    rc.rider_cost_per_order                                                AS rider_cost,
    c.packaging_cost_per_order                                             AS packaging_cost,
    CASE WHEN o.band = 'Night' THEN sn.store_cost / sn.orders ELSE 0 END   AS store_cost,
    c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee
        - rc.rider_cost_per_order - c.packaging_cost_per_order             AS margin_before_store,
    c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee
        - rc.rider_cost_per_order - c.packaging_cost_per_order
        - CASE WHEN o.band = 'Night' THEN sn.store_cost / sn.orders ELSE 0 END AS margin
FROM clean_orders o
JOIN rider_cost rc ON rc.hour = o.hour
CROSS JOIN cost_sheet c
LEFT JOIN store_nights sn ON sn.store_id = o.store_id AND sn.night = o.order_date AND o.band = 'Night';

CREATE OR REPLACE VIEW launch_orders AS SELECT * FROM order_economics WHERE since_launch;
