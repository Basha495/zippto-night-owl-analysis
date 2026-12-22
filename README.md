# Zippto Night Owl analysis

Reproducible analysis of the supplied 16-week dataset. The report with the 12 answers, cleaning log, experiment readout and bonus analysis is in [REPORT.md](REPORT.md). A standalone one-page executive brief is [CFO_MEMO.md](CFO_MEMO.md).

## Run

Python 3.10+ with pandas and numpy:

```powershell
python -m pip install -r requirements.txt
python download_data.py
python analyze.py
```

For the interactive dashboard:

```powershell
streamlit run dashboard.py
```

The dashboard filters by city, day/night band, launch week, and experiment group, and includes drill-down rows, the 4-week night forecast, and the day-order cohort comparison. `analysis.sql` contains the central query logic. The script writes `results.json`, `cleaned_orders.csv`, and `powerbi_aggregate.csv`.

The raw order/customer/assignment files and generated cleaned order extract are excluded from Git to keep the public repository compact. `download_data.py` retrieves the official input ZIP from the dataset URL below. The small reference files used for costing are included in `data/`. The aggregated `powerbi_aggregate.csv` contains no customer or order IDs and is the safe input for Power BI.

## Data note

Naive app timestamps are IST. Legacy timestamps ending in `Z` are converted from UTC to IST. The report states each quality adjustment and its measured row counts.

Official dataset: [Zippto Night Owl v1.1](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip).
