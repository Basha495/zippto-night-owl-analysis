# Zippto Night Owl Analysis

Reproducible analysis of the 16-week Zippto Night Owl dataset (`v1.1`, 3 Aug–22 Nov 2026 IST) answering whether midnight-to-4 AM delivery burns cash or builds a habit.

## Key Deliverables
- [`REPORT.md`](REPORT.md) — full decision memo, 12 SQL-verified answers, experiment readout, and AI judgment log
- [`CFO_MEMO.md`](CFO_MEMO.md) — standalone 1-page executive brief
- [`DATA_QUALITY.md`](DATA_QUALITY.md) — complete M1 data quality audit, reconciliation waterfall, and UTC→IST misclassification matrix
- [`analysis.sql`](analysis.sql) + [`verify_sql.py`](verify_sql.py) — runnable SQL queries verified 100% against `results.json`
- [`analyze.py`](analyze.py) — vectorized cleaning, invariant assertions, costing, experiment, and aggregation pipeline
- [`dashboard.py`](dashboard.py) — interactive Streamlit dashboard (plus `powerbi_aggregate.csv` for Power BI)

## Reproduce Locally

Python 3.10+ with `pandas`, `numpy`, and `streamlit`:

```powershell
python -m pip install -r requirements.txt
python download_data.py
python analyze.py
python verify_sql.py
streamlit run dashboard.py
```

## Build Log (5-Day Progressive Work, 22–26 Dec 2026 IST)
- **Day 1 (22 Dec):** Vectorized UTC→IST pipeline, complete M1 audit + reconciliation assertions, SQLite verification of all 12 queries, fixed post-launch order count (`173,726`) & grain labels in `REPORT.md`.
- **Day 2 (23 Dec):** Planned — M2 full hour-band unit economics, store-night break-even analysis, control vs free-delivery margins by city, and expanded M7 AI judgment log.
- **Day 3 (24 Dec):** Planned — M4 SRM & pre-period balance tests, p-values, novelty fade test, plus Bonus DiD daytime spillover & forecast improvements.
- **Day 4 (25 Dec):** Planned — Standalone deployable Streamlit dashboard (from committed aggregates) with city→store→hour drill-down and "Ask the Data" chat tab.
- **Day 5 (26 Dec):** Planned — Exported 1-page `CFO_MEMO.pdf` & `REPORT.pdf`, end-to-end tests, and final submission checklist.

## Data Note
Raw order/customer/rider/assignment CSVs and `cleaned_orders.csv` are excluded via `.gitignore` to keep the public repository compact. `download_data.py` fetches the official archive (`data/cost_sheet.json`, `data/cost_rider_by_hour.csv`, `data/stores.csv`, `data/questions.md`, and `data/README.md` are tracked for auditability).

Official dataset: [Zippto Night Owl v1.1](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip).
