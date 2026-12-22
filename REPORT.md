# Zippto Night Owl | decision memo and analysis

**Decision: pause broad free delivery and make night service conditional on store-level economics.** Nights are currently contribution-negative, although on-time delivery and repeat behavior are strong. Pilot tighter operations and targeted fee offers only where contribution improves.

## Evidence for the decision

1. Across 174,461 delivered orders since launch, night orders are 16.89% of volume. Night AOV is ₹475.08 vs ₹575.30 by day. Night on-time delivery is 80.31%, above the daytime 66.58%.
2. Night contribution is **-₹21.52/order** versus ₹97.17/day. The build is ₹113.71 net revenue less ₹58 rider, ₹7 packaging, and ₹70.23 allocated store cost. Every city is negative: Bengaluru -₹1.77, Mumbai -₹9.41, Gurugram -₹50.65, Hyderabad -₹52.14. Focus the turnaround on Hyderabad and Gurugram.
3. Free delivery users placed 0.747 night orders each versus 0.650 in control (+14.85%, +0.0966 order/user, approximate 95% CI +0.067 to +0.126). Night buyer conversion was 21.53% vs 21.18%. Night AOV was essentially unchanged (₹475.54 vs ₹474.54), but contribution was -₹32.92/order vs -₹8.31 in control. The frequency gain comes with a costly subsidy.

## Risks and limits

Assignment counts are close (21,098 vs 20,902) and city mix is similar, but this is a limited balance check; assignment timing and pre-period covariate balance should be inspected before a causal claim. Delivered-order buyer conversion is not app or checkout conversion. The dataset provides eight post-launch weeks; free delivery night orders per assigned user fall from 0.108 in week 1 to 0.084 in week 8, converging to control (0.084), consistent with a novelty fade, though weekly estimates are noisy. Store costs allocate fixed cost for all 56 launch nights, including zero-order store-nights.

## Data quality log (raw → cleaned)

| Issue | Rows / before | Fix and after |
|---|---:|---|
| Duplicate order IDs | 340,249 raw rows; 3,702 excess rows | Normalize to IST, retain one business row per `order_id`; 336,547 unique rows remain. Duplicates can differ in city case and timestamp representation. |
| City spelling/case | 13 observed labels | Map `Bengaluru/Bangalore/BLR`, `Mumbai/Bombay`, `Gurugram/Gurgaon`, `Hyderabad/Hyd` to four canonical cities. Canonical delivered-order rows: 316,981. |
| UTC / IST timestamp mix | 102,224 rows end in `Z`; 238,025 are naive app timestamps | Parse `Z` as UTC and convert to Asia/Kolkata; localize naive app timestamps as IST. Classification is on converted IST. |
| Refund rows | 10,128 refund rows, including negative GMV | Keep out of delivered-order count; link `*-R` refund IDs to the parent order and subtract refunded GMV in net GMV/refund rate. |
| Test orders | 917 raw rows flagged `is_test` | Exclude test orders; final all-period delivered set has 316,981 orders. |
| Non-delivered orders | 8,793 cancelled rows | Exclude; analysis population is delivered orders only. |

## Twelve answers

Each item includes the compact query logic used by `analyze.py` (cleaned relations are created there). Currency is INR. Query fragments are pandas-equivalent SQL logic; timestamp and refund normalization occur first.

| # | Answer | Query |
|---|---|---|
| 1 | **316,981 delivered orders** after dedupe and test exclusion. | `SELECT COUNT(*) FROM clean_orders WHERE status='DELIVERED' AND NOT is_test;` |
| 2 | **Bengaluru ₹32,123,771.74; Mumbai ₹29,164,027.49; Gurugram ₹17,017,372.66; Hyderabad ₹16,815,852.52** net GMV. | `SELECT city, SUM(gmv)+SUM(refund_gmv) FROM launch_orders GROUP BY city ORDER BY 2 DESC;` |
| 3 | **16.89%** night share. | `SELECT 100.0*COUNT(*) FILTER(WHERE band='Night')/COUNT(*) FROM launch_orders;` |
| 4 | **Night ₹475.08; day ₹575.30** AOV. | `SELECT band, AVG(gmv) FROM launch_orders GROUP BY band;` |
| 5 | **Night 80.31%; day 66.58%** on time. | `SELECT band, 100.0*AVG(CASE WHEN delivered_minutes<=promised_minutes THEN 1 ELSE 0 END) FROM launch_orders GROUP BY band;` |
| 6 | **Night -₹21.52/order; day ₹97.17/order.** | `SELECT band, AVG(.22*(gmv-discount)+delivery_fee-rider_cost-7-store_cost) FROM launch_orders GROUP BY band;` |
| 7 | **Hyderabad**, at **-₹52.14/night order**. | `SELECT city, AVG(margin) FROM launch_orders WHERE band='Night' GROUP BY city ORDER BY 2;` |
| 8 | **85.72%** of night buyers placed at least two night orders. | `SELECT AVG(CASE WHEN n>=2 THEN 1.0 ELSE 0 END) FROM (SELECT customer_id,COUNT(*) n FROM launch_orders WHERE band='Night' GROUP BY 1);` |
| 9 | **Night 2.72%; day 1.81%** refunded GMV / GMV. | `SELECT band, -100.0*SUM(refund_gmv)/SUM(gmv) FROM launch_orders GROUP BY band;` |
| 10 | **3,702 duplicate rows removed.** | `SELECT COUNT(*)-COUNT(DISTINCT order_id) FROM raw_orders;` |
| 11 | **102,224 raw UTC-stamped rows.** | `SELECT COUNT(*) FROM raw_orders WHERE created_at LIKE '%Z';` |
| 12 | **Free delivery 0.747 night orders/user; control 0.650; lift +14.85%.** | `SELECT experiment_group, SUM(night_orders)*1.0/COUNT(*) FROM assigned_users LEFT JOIN launch_orders USING(customer_id) GROUP BY 1;` |

## Experiment and AI judgment

The experiment is analyzed intention-to-treat: all assigned users remain in their assigned denominator, including users with zero delivered orders. Night orders/user is the primary metric; all orders/user rises from 4.071 to 4.201 (+0.129, 95% CI +0.064 to +0.195). The randomization check compares assigned counts and city mix. Approximate user-level 95% Welch interval for night orders/user difference is +0.067 to +0.126. Buyer conversion difference is +0.35 percentage points (95% CI -0.43 to +1.14 pp, not significant). Night AOV is ₹475.54 free vs ₹474.54 control; the buyer-level AOV difference is -₹0.45 (95% CI -₹6.45 to +₹5.56, not significant). Night contribution is -₹32.92/order free vs -₹8.31 control; buyer-level difference -₹24.75/order (95% CI -₹26.36 to -₹23.14). Frequency and margin differences are significant by the approximate user-level intervals. These are unadjusted Welch intervals, not randomization-inference p-values. Week-by-week lift and complete output are in `results.json`; the treatment effect tapers substantially by week 8. Margin build-up is available by city and band in `results.json`.

## Bonus: does the habit travel into daytime, and what comes next?

Night users averaged **3.44 day orders/customer** during launch, versus **3.97** for customers with day orders only; 86.3% of night users also placed a day order. This comparison is descriptive and selection-biased, so it is not evidence that night access reduces daytime demand. A transparent OLS trend on the eight weekly night totals forecasts 3,436 orders in launch week 9, falling to 3,281 by week 12. The week-12 95% prediction interval is broad (2,942–3,620); use this as a planning baseline, not a reliable demand commitment. Full forecast values and weekly actuals are in `results.json`.

The separate one-page [CFO memo](CFO_MEMO.md) is ready for sharing with the report.

AI helped draft the cleaning and metric code and surface the mixed timestamp representations. I checked the dedupe pattern by comparing duplicate IDs after UTC-to-IST conversion, reconciled counts to raw status totals, and recomputed margin from the cost sheet. An early AI-style assumption that all timestamps were local would misclassify the night window; UTC conversion materially shifts hour. The final script parses timestamps with explicit mixed-format handling and reports the source marker count.

## Reproduce

Run `python analyze.py` from this directory to regenerate `results.json` and `cleaned_orders.csv`. Run `streamlit run dashboard.py` for the filtered dashboard. Raw dataset files are included in `data/` for reproducibility.
