# Zippto Night Owl

[![Verify Repository Integrity](https://github.com/Basha495/zippto-night-owl-analysis/actions/workflows/verify.yml/badge.svg)](https://github.com/Basha495/zippto-night-owl-analysis/actions/workflows/verify.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Build Progress](https://img.shields.io/badge/build-Day%203%20of%205-informational)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Do Zippto's midnight-to-4 AM grocery orders lose cash or build a habit?** India AI Open, Round 2 — Data Analyst.

> **Answer: Nights lose −₹21.52/order blended (−₹631.5k over 56 nights) vs +₹97.17/order by day — but do NOT shut them down.** Without the ₹25 free-delivery waiver (`control` arm), **Bengaluru (+₹10.66/order) and Mumbai (+₹4.52/order) are already profitable.** Ending free delivery and consolidating Gurugram & Hyderabad from 4 → 2 night stores swings the 8-week P&L to **+₹95.2k** even with −10% volume (up to **+₹359.3k** with ₹10/order rider batching).

---

## Run it

```powershell
python -m pip install -r requirements.txt
python download_data.py        # fetches official v1.1 archive into data/ (raw CSVs stay gitignored)
python analyze.py              # cleans 340,249 rows -> results.json + powerbi_aggregate.csv
python unit_economics.py       # builds M2 hour-band, store-night & scenario tables
python experiment_analysis.py  # M4 SRM/balance, novelty decay, DiD spillover & 4w forecast
python verify_sql.py           # executes all 12 queries in analysis.sql (SQLite) & asserts exact match
python tests/check_repo_integrity.py
```

---

## 1. Data quality (M1)

Full audit, reconciliation checks, and UTC→IST matrix: [`DATA_QUALITY.md`](DATA_QUALITY.md). Cleaning runs in [`analyze.py`](analyze.py) and asserts **0 violations** across 15 integrity checks.

| Step | Issue | Fix | Rows affected | Before | After |
|---|---|---|---:|---:|---:|
| 1 | Mixed UTC & IST timestamps | Convert `...Z` (`legacy_pos`) from UTC → IST (+05:30); localize naive `app` timestamps as IST | 102,224 | 340,249 | 340,249 |
| 2 | City spelled 13 ways (incl. trailing spaces) | Strip, lowercase, map explicitly to 4 canonical cities (0 unmapped) | 102,359 | 340,249 | 340,249 |
| 3 | Duplicate `order_id` rows | Deduplicate **after** IST & city normalization (1,133 exact copies; 1,547 `app+legacy_pos` pairs) | 3,702 | 340,249 | 336,547 |
| 4 | Test orders (`is_test = True`) | Drop flagged test rows (1 test customer ID; 0 in experiment assignment) | 900 | 336,547 | 335,647 |
| 5 | Cancelled orders | Drop `status = 'CANCELLED'` (all have NULL `delivered_minutes`) | 8,661 | 335,647 | 326,986 |
| 6 | Refunds as separate negative rows | Strip `-R`, link 100% (0 orphans) to parent `order_id`, subtract from net GMV | 10,005 | 326,986 | **316,981** |
| 7 | Refunds dated in the other band (+6h lag) | Attribute every refund to its **parent order's IST time**, not refund time | 4,303 | 316,981 | 316,981 |

- **Why time & city come first:** 1,794 duplicate pairs differ in raw city spelling and 1,547 differ in raw timestamp string — normalizing first proved **0 conflicts** on canonical city, IST timestamp, GMV, or status.
- **Why UTC conversion matters:** Leaving `Z` rows in UTC misclassifies **12,258** post-launch delivered orders (**8,904** true night orders vanish into day; **3,354** day orders look like night) and drops **172** launch-night orders before 28 Sep.
- **Each dropped row is counted once:** Sequential counts reflect rows removed *after* earlier steps (e.g., 17 duplicate test rows are removed in step 3). Post-launch (`>= 28 Sep 2026 00:00 IST`): **173,726** delivered orders (**29,343** night, **144,383** day).

---

## 2. Unit economics (M2)

Full 16-store matrix, break-even math, promo stacking, and scenario model: [`UNIT_ECONOMICS.md`](UNIT_ECONOMICS.md).

### Night vs Day margin build-up (₹ per delivered order, since launch)

| Component (₹ / order) | Night (00:00–03:59) | Day (06:00–23:59) |
|---|---:|---:|
| GMV | 475.08 | 575.30 |
| Discount | 10.84 | 11.73 |
| Delivery fee (blended) | 11.58 | 15.00 |
| **Net revenue** (`22% × (GMV − discount) + fee`) | **113.71** | **138.99** |
| Rider cost | 58.00 | 34.81 |
| Packaging | 7.00 | 7.00 |
| **Margin before night store cost** | **48.71** | **97.17** |
| Allocated night store cost (₹2,300 × 896 store-nights) | 70.23 | 0.00 |
| **Contribution margin** | **−21.52** | **97.17** |

### Contribution margin by hour slot & city (₹ / order)

| Hour slot (IST) | Bengaluru | Mumbai | Gurugram | Hyderabad | All |
|---|---:|---:|---:|---:|---:|
| 00:00–02:00 | −1.96 | −9.26 | −51.11 | −52.31 | −21.48 |
| 02:00–04:00 | −1.28 | −9.81 | −49.54 | −51.72 | −21.62 |
| **Night** | **−1.77** | **−9.41** | **−50.65** | **−52.14** | **−21.52** |
| 04:00–12:00 | 97.70 | 97.62 | 98.12 | 96.94 | 97.61 |
| 12:00–17:00 | 99.50 | 98.39 | 99.33 | 98.11 | 98.88 |
| 17:00–22:00 | 96.97 | 97.74 | 98.04 | 97.99 | 97.58 |
| 22:00–24:00 | 88.85 | 90.41 | 90.26 | 91.37 | 90.02 |
| **Day** | **96.98** | **97.14** | **97.63** | **97.14** | **97.17** |

*(Stores are closed 04:00–05:59 IST. Because ₹2,300/store-night is a shift-level cost shared across night orders, this table cannot rank individual night hours.)*

### What blended numbers hide: Control (`₹25` fee) vs Free Delivery (`₹0`)

| City | Control margin/ord (`₹25` fee) | Free-del margin/ord (`₹0`) | Actual ord / store-night | Break-even (`₹25` fee) | 56-night P&L (blended) |
|---|---:|---:|---:|---:|---:|
| **Bengaluru** (4 stores) | **+₹10.66** (+₹50.4k) | −₹12.78 (−₹68.2k) | **45.0** | 36.7 | −₹17.8k |
| **Mumbai** (4 stores) | **+₹4.52** (+₹18.4k) | −₹20.95 (−₹102.8k) | **40.1** | 37.3 | −₹84.4k |
| **Gurugram** (4 stores) | −₹37.29 (−₹88.9k) | −₹61.82 (−₹176.4k) | 23.4 | 37.5 | −₹265.4k |
| **Hyderabad** (4 stores) | −₹38.57 (−₹92.8k) | −₹64.44 (−₹171.1k) | 22.6 | 36.6 | −₹263.9k |

- **Orders pay for riders & bags, not dark stores:** Every city clears ~₹48–50/order before fixed cost. Low night volume in Gurugram & Hyderabad drives **84%** of the −₹631.5k loss (`₹100/order` fixed cost vs `₹51/order` in Bengaluru).
- **Zero store-nights missed:** All 16 night-enabled stores had orders on all 56 launch nights (`min=10, median=31, max=66`), so `₹2,060,800` total fixed cost is fully allocated.
- **Free delivery breaks the unit math:** It pushes break-even from **37.0 → 61.9 orders/store-night** (+67%), and stacking `NIGHT15` promos on free delivery loses **−₹45.23/order**.
- **Refund drag:** Taking back the 22% margin on refunded goods cuts **Night to −₹24.36** (−₹2.84) and **Day to +₹94.88** (−₹2.29).
- **Turnaround math (56 nights):** Ending free delivery alone still loses **−₹237.7k** (flat vol). Adding **4 → 2 night stores** in Gurugram & Hyderabad flips it to **+₹95.2k** even at −10% volume (**+₹359.3k** with ₹10/order rider batching).

---

## 3. The 12 business answers (M3)

Every answer below is produced by [`analysis.sql`](analysis.sql) and verified 100% against `results.json` by [`verify_sql.py`](verify_sql.py). Currency is INR; Q2–Q9 and Q12 cover post-launch orders (`>= 28 Sep 2026 00:00 IST`).

| # | Question | Answer |
|---|---|---|
| 1 | Delivered orders after cleaning (all 16 weeks) | **316,981** |
| 2 | Net GMV by city since launch, ranked | **1. Bengaluru ₹32,123,771.74 · 2. Mumbai ₹29,164,027.49 · 3. Gurugram ₹17,017,372.66 · 4. Hyderabad ₹16,815,852.52** |
| 3 | Share of orders since launch that are night | **16.89%** (29,343 of 173,726) |
| 4 | Average order value (GMV) | **Night ₹475.08 · Day ₹575.30** |
| 5 | On-time % (within promised minutes) | **Night 80.31% · Day 66.58%** *(see SLA note below)* |
| 6 | Contribution margin per order | **Night −₹21.52 · Day +₹97.17** |
| 7 | City with most negative margin per night order | **Hyderabad (−₹52.14)** |
| 8 | Night repeat rate (≥2 night orders) | **85.72%** |
| 9 | Refund rate (refunded GMV / GMV) | **Night 2.72% · Day 1.81%** |
| 10 | Duplicate order rows removed | **3,702** |
| 11 | Raw rows stamped in UTC (`...Z`) | **102,224** |
| 12 | Night orders per assigned user (experiment) | **Free delivery 0.7467 · Control 0.6501 · Lift +14.85%** |

> **Why night looks more on-time (Q5):** It is **not** faster. **100% of night orders get a 15-minute promise vs 10 minutes by day.** Average delivery takes **12.51 min** at night vs **9.12 min** by day (+3.39 min slower); only **28.35%** of night orders arrive within 10 minutes.

---

## 4. Experiment readout (M4) & bonus highlights

Full balance tests, city-level heterogeneity, weekly novelty table, DiD spillover & DOW forecast: [`EXPERIMENT.md`](EXPERIMENT.md).

| Check / Metric | Unit | Free Delivery | Control | Diff / Lift | p-value | Verdict |
|---|---|---:|---:|---:|---:|---|
| SRM (50/50 split) | Assigned users | 21,098 | 20,902 | χ² = 0.9147 | 0.3389 | ✅ Pass |
| City mix / Pre-orders | Assigned users | — | 3.41 vs 3.41 | −0.0065 | 0.8257 | ✅ Balanced |
| **Night orders / user (ITT)** | Assigned user | 0.7467 | 0.6501 | **+0.0966 (+14.85%)** | **1.66e-10** | ✅ Significant |
| Night buyer conversion | Assigned user | 21.53% | 21.18% | +0.35 pp | 0.3773 | Not significant |
| Night repeat rate (≥2 ord) | Night buyer | 88.11% | 83.26% | +4.85 pp | 5.15e-11 | ✅ Frequency driver |
| Night margin / user (ITT) | Assigned user | −₹24.58 | −₹5.40 | **−₹19.18** | 8.73e-180 | ❌ Destroys margin |
| **Novelty decay (W1 → W8)** | User-week panel | +36.57% → | −0.03% (W8) | −0.0034 / wk | **5.37e-14** | ❌ Lift vanishes |
| Causal DiD: Day orders | Assigned user | +0.0464 | +0.0072 | +0.0392 | 0.1252 | No causal spillover |

- **Bonus forecast (Weeks 9–12):** Blended OLS slopes down (`3,436 → 3,281/wk`) from fading novelty, whereas control-arm steady-state (scaled to 42k users) holds near **3,413–3,560/wk** (**14,123** over 4 weeks).

---

## 5. Deep-dive docs & repository map

| File | Purpose |
|---|---|
| [`CFO_MEMO.md`](CFO_MEMO.md) | 1-page executive memo: decision, 3 evidence points, action table, risks |
| [`REPORT.md`](REPORT.md) | Full report: M1–M7 including SQL queries, experiment summary, and **AI judgment log** |
| [`DATA_QUALITY.md`](DATA_QUALITY.md) | Full M1 audit, UTC→IST matrix, refund lag, nulls & referential checks |
| [`UNIT_ECONOMICS.md`](UNIT_ECONOMICS.md) | Full M2 analysis: 16-store matrix, break-even, SLA audit, promo stacking & scenarios |
| [`EXPERIMENT.md`](EXPERIMENT.md) | Full M4 readout: SRM, balance, exact p-values, novelty decay, DiD spillover & 4w forecast |
| [`analyze.py`](analyze.py) · [`unit_economics.py`](unit_economics.py) · [`experiment_analysis.py`](experiment_analysis.py) | Reproducible cleaning, costing, invariant assertions, M2 & M4 pipelines |
| [`analysis.sql`](analysis.sql) · [`verify_sql.py`](verify_sql.py) | All 12 SQL queries + automated SQLite reconciliation harness |
| [`dashboard.py`](dashboard.py) | Interactive Streamlit dashboard *(standalone aggregate rebuild scheduled Day 4)* |
| [`powerbi_aggregate.csv`](powerbi_aggregate.csv) · [`store_economics_aggregate.csv`](store_economics_aggregate.csv) | PII-free publish-safe aggregates (zero customer/order/rider IDs; verified by CI) |
| [`tests/check_repo_integrity.py`](tests/check_repo_integrity.py) · [`.github/workflows/verify.yml`](.github/workflows/verify.yml) | Automated GitHub Actions CI checking syntax, zero leaked raw CSVs & exact order totals |
| [`download_data.py`](download_data.py) · [`data/`](data/) | Dataset fetcher + tiny reference inputs (`cost_sheet.json`, `cost_rider_by_hour.csv`, `stores.csv`, `questions.md`) |

*Raw operational CSVs (`data/orders.csv`, `customers.csv`, `riders.csv`, `experiment_assignment.csv`) and `cleaned_orders.csv` are excluded via `.gitignore`. Official source: [Zippto Night Owl v1.1](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip).*

---

## 6. Build progress (22–26 Dec 2026 IST)

| Day | Date | Milestone | Status |
|---|---|---|---|
| **Day 1** | 22 Dec | Vectorized UTC→IST pipeline, M1 audit & assertions, SQLite verification (Q1–Q12), CI checks | ✅ Done |
| **Day 2** | 23 Dec | M2 hour-band waterfall, control vs free-del margins, 16-store break-even, SLA audit, M7 log | ✅ Done |
| **Day 3** | 24 Dec | M4 SRM & pre-period balance tests, exact p-values, novelty-fade test, Bonus DiD & forecast | ✅ Done |
| **Day 4** | 25 Dec | Standalone Streamlit dashboard (no gitignored CSV deps), drill-down & "Ask the Data" chat | ⏳ Planned |
| **Day 5** | 26 Dec | Exported `CFO_MEMO.pdf` & `REPORT.pdf`, live link, final submission & walkthrough checklist | ⏳ Planned |
