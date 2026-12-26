# Zippto Night Owl: do nights burn cash or build a habit?

India AI Open, Round 2, Data Analyst.

Zippto, a grocery delivery company, began delivering from midnight to 4 AM on 28 September 2026. This project uses 16 weeks of orders (340,249 raw rows) to decide whether to keep nights, and whether free night delivery is worth its cost.

**Both, but the habit does not need free delivery.** Nights lost ₹6.3 lakh in 8 weeks (−₹21.52 an order, against +₹97.17 by day). Customers do come back at night. Free delivery raised night orders by 15%, but it needed 66% to pay for itself, and the lift had faded to about zero by week 8.

**Decision:** charge everyone the ₹25 fee, keep Bengaluru and Mumbai, and trial Gurugram and Hyderabad on 2 night stores each instead of 4.

| Read | What it is |
|---|---|
| [CFO memo (PDF)](report/CFO_Memo.pdf) | One page: decision, evidence, risks |
| [Report (PDF)](report/Zippto_Night_Owl_Report.pdf) | Data quality, unit economics, 12 answers, experiment, bonus |
| [Answer table](ANSWERS.md) | The 12 answers, each with its query |
| [Live dashboard](https://basha495-zippto-night-owl-analysis-dashboard-hayvra.streamlit.app) | Filter by city, hour band, week and experiment group, drill down to single orders, download the numbers, and ask the data |

![Dashboard overview](report/dashboard.jpg)

## Five days of work

| Day | What was done | Commits |
|---|---|---|
| **1** (22 Dec) | Audited the raw data, fixed time zones, city names and duplicates, and answered the 12 questions | [1594885], [0d703d4] |
| **2** (23 Dec) | Built margin per order by hour band and city, and the orders each store needs to break even | [4568566], [710b5ff] |
| **3** (24 Dec) | Analysed the experiment: random split, lift, fading effect, 4-week forecast. Then rebuilt the whole analysis in SQL and corrected an earlier result: Mumbai breaks even, it is not profitable | [f649ce4], [7d03b5d] |
| **4** (25 Dec) | Put the dashboard online, redesigned it, fixed the order of the weekly charts and made it work on phones | [2ade561], [7449519] |
| **5** (26 Dec) | Proofread the memo and report, fixed "ask the data" for questions about the highest loss, added margin by order size, a step-by-step margin chart, lift by city and CSV downloads, and built the final PDFs | [13084b1], [all commits] |

[1594885]: https://github.com/Basha495/zippto-night-owl-analysis/commit/1594885
[0d703d4]: https://github.com/Basha495/zippto-night-owl-analysis/commit/0d703d4
[4568566]: https://github.com/Basha495/zippto-night-owl-analysis/commit/4568566
[710b5ff]: https://github.com/Basha495/zippto-night-owl-analysis/commit/710b5ff
[f649ce4]: https://github.com/Basha495/zippto-night-owl-analysis/commit/f649ce4
[7d03b5d]: https://github.com/Basha495/zippto-night-owl-analysis/commit/7d03b5d
[2ade561]: https://github.com/Basha495/zippto-night-owl-analysis/commit/2ade561
[7449519]: https://github.com/Basha495/zippto-night-owl-analysis/commit/7449519
[13084b1]: https://github.com/Basha495/zippto-night-owl-analysis/commit/13084b1
[all commits]: https://github.com/Basha495/zippto-night-owl-analysis/commits/main

## The 12 answers

| # | Question | Answer |
|---|---|---|
| 1 | Delivered orders after cleaning, 16 weeks | 316,981 |
| 2 | Net GMV by city since launch | Bengaluru ₹32,123,771.74; Mumbai ₹29,164,027.49; Gurugram ₹17,017,372.66; Hyderabad ₹16,815,852.52 |
| 3 | Night share of orders | 16.89% |
| 4 | Average order value | Night ₹475.08, day ₹575.30 |
| 5 | On-time % | Night 80.31%, day 66.58% (night is promised in 15 minutes, day in 10) |
| 6 | Contribution margin per order | Night −₹21.52, day ₹97.17 |
| 7 | Most negative night margin | Hyderabad (−₹52.14) |
| 8 | Night repeat rate | 85.72% |
| 9 | Refund rate | Night 2.72%, day 1.81% |
| 10 | Duplicate rows removed | 3,702 |
| 11 | Raw rows in UTC | 102,224 |
| 12 | Night orders per assigned user | Free delivery 0.7467, control 0.6501, lift +14.85% |

## The evidence in two tables

**Free delivery raises orders but does not pay.** 42,000 users were split at random: 21,098 got free night delivery and 20,902 were charged ₹25.

| Free delivery against control | Effect | 95% confidence interval |
|---|---|---|
| Night orders per user | +14.9% | 10.1% to 19.8% |
| The same, last 2 weeks only | +3.7% | −2.2% to 9.9% |
| Users who placed a night order | +0.35 points | −0.43 to 1.14 points |
| Night margin per user, before store cost | −₹12.48 | −₹14.16 to −₹10.80 |

**Break-even depends on orders per store.** If everyone paid the ₹25 fee, with 4 night stores in each city:

| City | Orders per store per night | Needed to break even | Margin per order (95% confidence interval) |
|---|---|---|---|
| Bengaluru | 42.6 | 37.2 | ₹7.90 (₹4.56 to ₹10.77) |
| Mumbai | 36.7 | 37.1 | −₹0.74 (−₹4.60 to ₹2.78) |
| Gurugram | 21.1 | 37.7 | −₹47.92 (−₹56.79 to −₹40.22) |
| Hyderabad | 21.5 | 36.3 | −₹43.85 (−₹52.42 to −₹36.62) |

## Also in the data: small night orders earn almost nothing

Among night orders that paid the ₹25 fee, those under ₹300 are 22% of orders but bring only 4% of the margin before store cost. Whether a minimum order value would help has not been tested, so it is an idea for the next experiment, not part of the decision.

## Run it

Python 3.13.

```bash
pip install -r requirements-analysis.txt
python download_data.py        # official dataset into data/
python src/pipeline.py         # clean, answer the 12 questions, export tables
python src/experiment.py       # experiment readout
python src/economics.py        # plans by city, habit, forecast
python src/build_report.py     # the two PDFs (needs Chrome or Edge)
python -m pytest               # checks everything
streamlit run dashboard.py
```

The dashboard alone needs only `requirements.txt` and no download.

## How it fits together

| Path | Role |
|---|---|
| [sql/01_clean.sql](sql/01_clean.sql) | Raw CSVs to clean tables: time zone, cities, duplicates, test orders, refunds, margin |
| [sql/02_answers.sql](sql/02_answers.sql) | The 12 queries |
| [src/](src) | Pipeline, experiment, economics and report scripts |
| [dashboard.py](dashboard.py), [metrics.py](metrics.py), [ask.py](ask.py) | Streamlit app, shared metric definitions, "ask the data" |
| [theme.css](theme.css), [static/](static) | Look of the app (adapted from the "Glassy Dashboard" design by @automateflows on 21st.dev), its font and background photo |
| [data/](data) | The brief's questions, cost sheet and store list. The large order files are downloaded, not stored here |
| [outputs/](outputs) | Result tables the report and app read |
| [app_data/](app_data) | Clean orders for the app, with customer and order IDs replaced by running numbers |
| [report/](report) | The two PDFs and the dashboard picture |
| [tests/](tests) | Recomputes all 12 answers in pandas from the raw files, and checks the app against them |

## Three choices worth knowing

1. **Time zone first, duplicates second.** 1,547 duplicate pairs are the same order stamped once in UTC and once in IST. After conversion, no night orders exist before launch, which confirms the fix.
2. **Refunds count at the parent order's time.** They are stamped 6 hours later, which would push 4,303 of them across the day/night line. As the cost sheet defines it, margin excludes refunds; the memo shows what changes if they are included.
3. **"With the fee" uses control-group demand.** Orders that exist only because delivery was free disappear with the waiver, while store costs stay. Ignoring this makes Mumbai look profitable when it only breaks even.
