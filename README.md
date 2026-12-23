# Zippto Night Owl Analysis

[![Verify Repository Integrity](https://github.com/Basha495/zippto-night-owl-analysis/actions/workflows/verify.yml/badge.svg)](https://github.com/Basha495/zippto-night-owl-analysis/actions/workflows/verify.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Dataset v1.1](https://img.shields.io/badge/dataset-v1.1%20(340k%20rows)-orange)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Progress](https://img.shields.io/badge/build-Day%202%20of%205-informational)

**End-to-end decision analysis for Zippto's midnight-to-4 AM delivery launch** (India AI Open, Round 2 — Data Analyst). Across **340,249 raw order rows** (16 weeks, 3 Aug–22 Nov 2026 IST), this repository settles the CFO vs Growth debate with reproducible Python & SQL verification:

> **Verdict:** **End blanket free delivery and consolidate Gurugram & Hyderabad from 4 → 2 night-enabled dark stores each.** Night demand is real and **Bengaluru (+₹10.66/ord) and Mumbai (+₹4.52/ord) are already profitable in control (`₹25` fee)**. Pairing the fee restoration with consolidation swings Night Owl from **−₹631.5k** to **~+₹95k** per 8 weeks even at −10% volume (up to **+₹359k** with ₹10 rider batching).

---

## Snapshot: Headline Results

| Metric | Night (00:00–03:59 IST) | Day (04:00–23:59 IST) | Takeaway |
|---|---:|---:|---|
| **Delivered orders (since launch)** | 29,343 (**16.89%**) | 144,383 (83.11%) | Real demand across 56 nights |
| **Average Order Value (GMV)** | ₹475.08 | ₹575.30 | −₹100 smaller night baskets |
| **On-Time %** | **80.31%** | 66.58% | +13.7 pp faster SLA performance |
| **Refund Rate (% of GMV)** | 2.72% | 1.81% | +0.91 pp higher night refund share |
| **Contribution Margin / Order** | **−₹21.52** | **+₹97.17** | Negative in all 4 cities (worst: Hyderabad −₹52.14) |
| **Night Repeat Rate (≥2 orders)** | **85.72%** | — | Strong repeat among night buyers |
| **Free-Delivery Experiment (ITT)** | **0.747** orders/user | Control: **0.650** | **+14.85% lift**, fades by week 8 |

*All 12 business questions and their SQL queries are verified 100% automatically by [`verify_sql.py`](verify_sql.py).*

---

## Pipeline Architecture

```mermaid
flowchart LR
    A["Raw CSVs (340,249 rows)<br/>orders, customers, stores,<br/>riders, assignment, costs"] --> B["analyze.py<br/>UTC→IST, dedupe, city map,<br/>refund link, invariant asserts"]
    B --> C["results.json<br/>+ powerbi_aggregate.csv<br/>(no PII / IDs)"]
    B --> D["cleaned_orders.csv<br/>(local, gitignored)"]
    D --> E["verify_sql.py<br/>+ analysis.sql (SQLite Q1–Q12)"]
    C --> F["REPORT.md / CFO_MEMO.md<br/>/ DATA_QUALITY.md"]
    C --> G["Streamlit Dashboard<br/>& Power BI"]
    E --> F
```

---

## Repository File Guide

### Reports & Documentation
| File | Description |
|---|---|
| [`REPORT.md`](REPORT.md) | Main analysis report covering executive decision, 3 evidence points, risks, M1 cleaning summary, all 12 SQL-verified answers, experiment readout, bonus preview, and AI judgment log. |
| [`CFO_MEMO.md`](CFO_MEMO.md) | Standalone 1-page executive memo summarizing the decision, 3 core evidence points, risks, and metric definitions. |
| [`DATA_QUALITY.md`](DATA_QUALITY.md) | Complete M1 audit: raw→cleaned row waterfall, duplicate breakdown (1,133 exact / 3,702 IDs), UTC→IST misclassification matrix (**12,258** flips prevented), refund linking, nulls, and referential integrity checks. |
| [`UNIT_ECONOMICS.md`](UNIT_ECONOMICS.md) | Complete M2 deep dive: 4 hour-band margin waterfall, city × experiment-arm margins, 16-store matrix, break-even orders/store-night (`37.0` control vs `61.9` free), `promised_minutes` SLA audit, promo stacking, and turnaround scenarios. |
| [`data/questions.md`](data/questions.md) | Official 12 business questions and definitions supplied with dataset `v1.1`. |
| [`data/README.md`](data/README.md) | Dataset overview supplied with Zippto Night Owl `v1.1`. |

### Analysis, SQL & Verification
| File | Description |
|---|---|
| [`download_data.py`](download_data.py) | Downloads and extracts the official Zippto Night Owl `v1.1` archive into `data/` (skips if already present). |
| [`analyze.py`](analyze.py) | Main reproducible pipeline: vectorized UTC→IST timestamp parsing, city canonicalization, deduplication, refund linking, store-night costing, experiment ITT metrics, 4-week OLS forecast, invariant assertions, and aggregate exports. |
| [`unit_economics.py`](unit_economics.py) | M2 unit economics module generating hour-band waterfalls, control vs free-delivery city margins, 16-store break-even matrix, SLA `promised_minutes` audit, promo stacking, and turnaround scenario P&Ls. |
| [`analysis.sql`](analysis.sql) | Clean, runnable SQLite/DuckDB-compatible queries for all 12 business questions (`-- Q1:` to `-- Q12:`). |
| [`verify_sql.py`](verify_sql.py) | Loads data into an in-memory SQLite database, executes all 12 queries in `analysis.sql`, and asserts exact reconciliation against `results.json`. |
| [`tests/check_repo_integrity.py`](tests/check_repo_integrity.py) | Lightweight CI check (runs without raw CSVs): Python syntax check, git leak check for large raw files, `results.json` invariant checks, PII-free `powerbi_aggregate.csv` validation, and SQL query presence check. |
| [`dashboard.py`](dashboard.py) | Interactive Streamlit dashboard (being upgraded to standalone aggregate-backed version with drill-down & "Ask the Data" chat on Day 4). |

### Reference Inputs & Safe Outputs
| File | Description |
|---|---|
| [`data/cost_sheet.json`](data/cost_sheet.json) | Cost parameters: 22% gross margin on goods, ₹7/order packaging, ₹2,300/store-night fixed cost. |
| [`data/cost_rider_by_hour.csv`](data/cost_rider_by_hour.csv) | Hourly rider cost per order (₹58 for 00–03 IST, ₹42 for 04–05 & 22–23, ₹34 for 06–21). |
| [`data/stores.csv`](data/stores.csv) | Store dimension table (28 stores across 4 cities; 16 night-enabled, 4 per city). |
| [`results.json`](results.json) | Full machine-readable summary output including `m1_audit`, 12-question metrics, margin components, experiment CIs, weekly series, forecast, and cohort breakdown. |
| [`powerbi_aggregate.csv`](powerbi_aggregate.csv) | Publish-safe aggregated table (`city × week × hour × band × experiment_group`) with **zero customer/order/rider IDs**, reconciling exactly to `173,726` post-launch delivered orders. |
| [`unit_economics_summary.json`](unit_economics_summary.json) | Structured M2 outputs (hour bands, hourly series, city × arm, store matrix, break-even, SLA audit, promo stacking, scenarios). |
| [`store_economics_aggregate.csv`](store_economics_aggregate.csv) | Publish-safe store-level aggregate (`city × store × week × band × experiment_group`, 704 rows, **zero PII/IDs**) for Day 4 Streamlit drill-down. |

### Repo Configuration
| File | Description |
|---|---|
| [`requirements.txt`](requirements.txt) | Python dependencies (`pandas>=2.2`, `numpy>=1.26`, `streamlit>=1.40`). |
| [`.github/workflows/verify.yml`](.github/workflows/verify.yml) | GitHub Actions workflow running `tests/check_repo_integrity.py` on every push and pull request. |
| [`.gitattributes`](.gitattributes) | Normalizes line endings (`LF`) across Windows/Linux checkouts. |
| [`.gitignore`](.gitignore) | Excludes large raw CSVs (`orders.csv`, `customers.csv`, `riders.csv`, `experiment_assignment.csv`), `cleaned_orders.csv`, and local secrets/caches. |
| [`LICENSE`](LICENSE) | MIT License (2026, Basha sk). |

---

## Quickstart: Reproduce Locally

Python 3.10+ recommended:

```powershell
python -m pip install -r requirements.txt
python download_data.py
python analyze.py
python verify_sql.py
python tests/check_repo_integrity.py
streamlit run dashboard.py
```

---

## Data Governance & Privacy

- Raw operational CSVs (`data/orders.csv`, `data/customers.csv`, `data/riders.csv`, `data/experiment_assignment.csv`) and `cleaned_orders.csv` are **excluded via `.gitignore`** and verified absent by CI.
- Only small reference files (<4 KB total) and publish-safe aggregates (`powerbi_aggregate.csv`, `results.json`) are committed.
- Official source dataset: [Zippto Night Owl v1.1](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip).

---

## 5-Day Progressive Build Log (22–26 Dec 2026 IST)

| Day | Date | Focus | Status |
|---|---|---|---|
| **Day 1** | 22 Dec | Vectorized UTC→IST pipeline, full M1 audit & assertions, SQLite verification of Q1–Q12, report consistency fixes (`173,726`), GitHub repo polish & CI checks | ✅ Done |
| **Day 2** | 23 Dec | M2 full hour-band unit economics, store-night break-even analysis, control vs free-delivery margins by city, `promised_minutes` SLA audit, turnaround scenarios, expanded M7 AI judgment log | ✅ Done |
| **Day 3** | 24 Dec | M4 SRM & pre-period balance tests, exact p-values, weekly novelty-decay test, plus Bonus DiD daytime spillover & enhanced 4-week forecast | ⏳ Scheduled |
| **Day 4** | 25 Dec | Standalone deployable Streamlit dashboard (from committed aggregates), city→store→hour drill-down, and Bonus "Ask the Data" chat tab | ⏳ Scheduled |
| **Day 5** | 26 Dec | Final polished `REPORT.pdf` & 1-page `CFO_MEMO.pdf`, `WALKTHROUGH_NOTES.md`, live-link integration, and final pre-deadline verification | ⏳ Scheduled |

---

## Submission Checklist
- [x] Public GitHub repo created after Round 2 unlock (22 Dec 2026)
- [x] Reproducible cleaning, M1 audit, and SQL-verified 12-question table
- [x] Automated CI integrity & PII-hygiene checks
- [x] M2 hour-band & break-even deep dive (Day 2)
- [ ] M4 statistical balance, p-values & novelty-fade readout (Day 3)
- [ ] Live Streamlit Community Cloud dashboard URL (Day 4, kept live until 31 Jan 2027)
- [ ] Public 1-page CFO memo PDF & final report PDF (Day 5, before 26 Dec 11:59 PM IST)
