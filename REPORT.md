# Zippto Night Owl | Decision Memo and Analysis

**Decision: end blanket free delivery and consolidate Gurugram & Hyderabad from 4 → 2 night-enabled dark stores each.** Nights are contribution-negative overall (−₹21.52/order; −₹631.5k over 56 nights), yet **Control (`₹25` fee)** orders are **already profitable** in Bengaluru (**+₹10.66/order**) and Mumbai (**+₹4.52/order**). Pairing the `₹25` fee with store consolidation swings the 8-week P&L to **~+₹95k** even under a conservative −10% volume haircut (full breakdown in [`UNIT_ECONOMICS.md`](UNIT_ECONOMICS.md)).

## Evidence for the decision

1. Across **173,726 delivered orders since launch** (28 Sep–22 Nov 2026 IST; 56 nights), night orders are **16.89%** of volume (29,343 night vs 144,383 day). Night AOV is ₹475.08 vs ₹575.30 by day. Headline night on-time % (80.31%) exceeds day (66.58%) **only because night has a 15-minute SLA promise vs 10 minutes by day** — actual night deliveries average **12.51 min** (+3.39 min slower; only **28.35%** arrive within 10 min).
2. Night contribution is **−₹21.52/order** versus **+₹97.17/day** (+₹97.98 core day `06–21`; +₹90.02 late evening `22–23`; `04–05` closed). The build is ₹113.71 net revenue less ₹58.00 rider, ₹7.00 packaging, and ₹70.23 allocated store cost. Blended city margins are Bengaluru −₹1.77, Mumbai −₹9.41, Gurugram −₹50.65, Hyderabad −₹52.14. Removing the `₹25` fee waiver turns Bengaluru (**+₹10.66/order**) and Mumbai (**+₹4.52/order**) positive; Gurugram/Hyderabad need **~37.0 orders/store-night** vs ~23 actual (**84%** of total night losses).
3. Free delivery users placed **0.747** night orders each vs **0.650** in control (**+14.85%**, +0.0966 order/user, approximate 95% Welch CI +0.067 to +0.126). Night buyer conversion was 21.53% vs 21.18% (95% CI −0.43 to +1.14 pp). Order-level night AOV was ₹475.54 vs ₹474.54 (buyer-level mean ₹473.89 vs ₹474.34, diff −₹0.45, 95% CI −₹6.45 to +₹5.56). Order-level night margin was −₹32.92 vs −₹8.31 in control (buyer-level mean −₹33.16 vs −₹8.41, diff −₹24.75, 95% CI −₹26.36 to −₹23.14). Free delivery + `NIGHT15` promo stacking plunges to **−₹45.23/order**.

## Risks and limits

Assignment passes **SRM (χ² = 0.9147, p = 0.3389)**, **city mix (p = 0.4925)**, and **pre-period orders (p = 0.8257)** / GMV (p = 0.5337). Signup tenure differs by −2.95 days (p = 0.0088, tiny |SMD| = 0.026); covariate-adjusted ITT is virtually identical (**+0.0968**, p = 1.49e-10 vs unadjusted +0.0966). Full readout: [`EXPERIMENT.md`](EXPERIMENT.md). Across the 8 post-launch weeks, free-delivery lift decays from **+36.57% in Week 1** (p = 5.6e-17) to **−0.03% in Week 8** (0.0842 vs 0.0843, p = 0.994; cluster-robust panel decay **−0.0034/wk, p = 5.37e-14**). Store costs allocate ₹2,300/night across all 16 night-enabled stores × 56 launch nights = 896 store-nights (verified 0 zero-order store-nights; total fixed cost ₹2,060,800).

## Data quality log (raw → cleaned)

Full audit, reconciliation waterfall, UTC→IST misclassification matrix, and dimension integrity checks are in [`DATA_QUALITY.md`](DATA_QUALITY.md).

| Issue | Rows / before | Fix and after |
|---|---:|---|
| Duplicate order IDs | 340,249 raw rows; 3,702 excess rows (1,133 exact copies) | Normalize to IST and canonicalize cities first, then keep one business row per `order_id`; **336,547** unique rows remain (0 conflicts on canonical city, IST timestamp, GMV, or status). |
| City spelling/case/spaces | 13 observed labels (incl. trailing spaces) | Map `Bengaluru/Bangalore/BLR/bengaluru `, `Mumbai/Bombay/mumbai`, `Gurugram/Gurgaon/gurugram`, `Hyderabad/Hyd/hyderabad ` to 4 canonical cities; **0** unmapped, **0** FK city mismatches. |
| UTC / IST timestamp mix | 102,224 raw rows end in `Z` (`legacy_pos`); 238,025 naive IST (`app`) | Parse `Z` as UTC and convert to `Asia/Kolkata`; localize naive `app` timestamps to IST. Prevents **12,258** Day↔Night misclassifications post-launch (**8,904** missed night orders) and **172** missed launch-night orders. |
| Refund rows | 10,128 raw rows (10,005 unique `*-R`, all negative GMV) | Exclude from order counts; link 100% (`0` orphans) to parent delivered `order_id` to compute net GMV and refund rate. |
| Test orders | 917 raw rows (900 unique `order_id`s, 1 test customer) | Exclude `is_test = True`; **0** test customers appear in `experiment_assignment.csv`. |
| Non-delivered orders | 8,793 raw rows (8,661 unique clean cancelled) | Exclude; analysis population is **316,981** clean delivered orders (16w) and **173,726** since launch. |

## Twelve answers (SQLite-verified via `verify_sql.py`)

Every query below matches [`analysis.sql`](analysis.sql) and is verified automatically against `results.json` by running `python verify_sql.py`. Currency is INR.

| # | Answer | Query |
|---|---|---|
| 1 | **316,981 delivered orders** (all 16 weeks after dedupe & test exclusion). | `SELECT COUNT(DISTINCT order_id) FROM clean_orders_all WHERE status='DELIVERED' AND is_test=0;` |
| 2 | **1. Bengaluru ₹32,123,771.74; 2. Mumbai ₹29,164,027.49; 3. Gurugram ₹17,017,372.66; 4. Hyderabad ₹16,815,852.52** net GMV. | `SELECT city_clean, ROUND(SUM(gmv)+SUM(refund),2) AS net_gmv_inr FROM launch_orders GROUP BY city_clean ORDER BY net_gmv_inr DESC;` |
| 3 | **16.89%** night share (29,343 of 173,726 orders). | `SELECT ROUND(100.0*SUM(CASE WHEN band='Night' THEN 1 ELSE 0 END)/COUNT(*),2) FROM launch_orders;` |
| 4 | **Night ₹475.08; Day ₹575.30** AOV. | `SELECT band, ROUND(AVG(gmv),2) FROM launch_orders GROUP BY band ORDER BY band DESC;` |
| 5 | **Night 80.31%; Day 66.58%** on time. | `SELECT band, ROUND(100.0*AVG(CASE WHEN delivered_minutes<=promised_minutes THEN 1.0 ELSE 0.0 END),2) FROM launch_orders GROUP BY band ORDER BY band DESC;` |
| 6 | **Night −₹21.52/order; Day ₹97.17/order.** | `SELECT band, ROUND(AVG(net_revenue-rider_cost-packaging-store_cost),2) FROM launch_orders GROUP BY band ORDER BY band DESC;` |
| 7 | **Hyderabad**, at **−₹52.14/night order**. | `SELECT city_clean, ROUND(AVG(margin),2) FROM launch_orders WHERE band='Night' GROUP BY city_clean ORDER BY 2 ASC LIMIT 1;` |
| 8 | **85.72%** of night buyers placed ≥2 night orders. | `SELECT ROUND(100.0*AVG(CASE WHEN night_cnt>=2 THEN 1.0 ELSE 0.0 END),2) FROM (SELECT customer_id, COUNT(*) night_cnt FROM launch_orders WHERE band='Night' GROUP BY customer_id);` |
| 9 | **Night 2.72%; Day 1.81%** refunded GMV / GMV. | `SELECT band, ROUND(-100.0*SUM(refund)/SUM(gmv),2) FROM launch_orders GROUP BY band ORDER BY band DESC;` |
| 10 | **3,702 duplicate order rows removed.** | `SELECT COUNT(*)-COUNT(DISTINCT order_id) FROM raw_orders;` |
| 11 | **102,224 raw UTC-stamped rows.** | `SELECT COUNT(*) FROM raw_orders WHERE created_at LIKE '%Z';` |
| 12 | **Free delivery 0.746706 night orders/user (15,754 / 21,098); Control 0.650129 (13,589 / 20,902); lift +14.85%.** | `SELECT a.experiment_group, COUNT(DISTINCT a.customer_id), SUM(CASE WHEN l.band='Night' THEN 1 ELSE 0 END), ROUND(1.0*SUM(CASE WHEN l.band='Night' THEN 1 ELSE 0 END)/COUNT(DISTINCT a.customer_id),6) FROM assignment a LEFT JOIN launch_orders l ON a.customer_id=l.customer_id AND l.band='Night' GROUP BY a.experiment_group;` |

## Experiment summary (ITT, unit-of-analysis clarified)

- **Primary metric (assigned user ITT):** Night orders/assigned user rose from 0.6501 (`control`, n=20,902) to 0.7467 (`free_delivery`, n=21,098): diff +0.0966, approximate 95% Welch CI [+0.0670, +0.1262]. All orders/assigned user rose from 4.0714 to 4.2006 (+0.1292, 95% CI [+0.0635, +0.1949]).
- **Buyer conversion (assigned user ITT):** 21.53% vs 21.18% (+0.35 pp, 95% CI [−0.43, +1.14] pp — not significant).
- **Night AOV:** order-level ₹475.54 vs ₹474.54; buyer-level mean ₹473.89 vs ₹474.34 (diff −₹0.45, 95% CI [−₹6.45, +₹5.56] — not significant).
- **Night contribution margin:** order-level −₹32.92 vs −₹8.31; buyer-level mean −₹33.16 vs −₹8.41 (diff −₹24.75, 95% CI [−₹26.36, −₹23.14] — significant deterioration).

## Bonus: daytime spillover (DiD) & enhanced 4-week forecast

- **Why naive cross-section misled:** Night users averaged **3.44** day orders/customer during launch vs **3.97** for day-only users (selection-biased because 4,420 zero-order users are omitted).
- **Causal DiD (`free_delivery` vs `control`, n = 42,000):** Daytime order change `+0.0464 vs +0.0072` → **DiD = +0.0392** (95% CI [−0.0109, +0.0893], **p = 0.1252** — no causal spillover or cannibalization). Daytime GMV DiD is +₹38.53 (p = 0.0184, SMD = 0.023), tempered by a tiny pre-trend drift (−0.0021/wk, p = 0.0325).
- **Enhanced 4-week forecast (Weeks 9–12):** Blended OLS slopes down (`3,436 → 3,281/wk`, 4w total 13,433) because free delivery's novelty spike fades (`−61.4/wk`). Control-arm steady-state scaled to 42k users stays stable/gently rising (`3,501 → 3,560/wk`, 4w total **14,123**; 8w mean **3,413/wk**). Day-of-week demand is flat (±2.8% around 524/night). Full details in [`EXPERIMENT.md`](EXPERIMENT.md).

## M7 — AI judgment (verified log)

- **Where AI helped:** drafting the vectorized UTC→IST cleaning pipeline, building the SQLite reconciliation harness (`verify_sql.py`), automating the 16-store × 56-night break-even matrix, and generating turnaround sensitivity scenarios across delivery fee, store count, and rider cost levers.
- **How I verified AI's work:** (1) 15 strict data-integrity assertions inside `analyze.py` (all 0 violations), (2) independent SQLite execution of all 12 queries in `analysis.sql` reconciled against `results.json`, (3) GitHub Actions CI (`tests/check_repo_integrity.py`) checking syntax, zero leaked raw CSVs, and PII-free aggregate totals on every push, and (4) checking underlying operational distributions (`promised_minutes`, `delivery_fee`, `store_id`) rather than trusting top-line averages.
- **Concrete places AI drafts were wrong / misleading:**
  1. **Order count error (Day 1):** an early AI-drafted report reported **174,461** delivered orders since launch instead of the verified **`173,726`**.
  2. **Mixed statistical grains (Day 1):** an early draft cited order-level experiment means (AOV ₹475.54 vs ₹474.54; margin −₹32.92 vs −₹8.31) alongside buyer-level Welch CIs (−₹0.45; −₹24.75) without clarifying the unit of analysis.
  3. **Naive SLA & blended-margin interpretation (Day 2):** an initial headline draft treated *"80.31% night on-time > 66.58% day"* as faster service and *"every city is negative"* as a blanket night-closure case. Auditing `promised_minutes` exposed that **night uses a 15-min SLA vs 10-min day** (actual night delivery is **+3.39 min slower**), and splitting by experiment arm revealed **Bengaluru (+₹10.66) and Mumbai (+₹4.52) control orders are already profitable**.
  4. **Over-claiming parallel pre-trends & blended forecast (Day 3):** an automated draft labeled the pre-trend slope difference (`p = 0.0325`) as *"Parallel pre-trends hold ✅"* and the GMV DiD (`p = 0.0184`) as *"Null spillover"* — checking raw p-values forced honest nuance (tiny SMD magnitude, minor pre-trend drift). Similarly, blended OLS forecast (`3,436 → 3,281`) conflates novelty fade with organic demand.

## Reproduce

```powershell
python download_data.py
python analyze.py
python unit_economics.py
python experiment_analysis.py
python verify_sql.py
python tests/check_repo_integrity.py
streamlit run dashboard.py
```

The standalone one-page executive brief is in [`CFO_MEMO.md`](CFO_MEMO.md).
