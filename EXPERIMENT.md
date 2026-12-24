# M4 Experiment Analysis & Bonus Causal/Forecast Readout — Zippto Night Owl

Reproduced by [`experiment_analysis.py`](experiment_analysis.py) → [`experiment_summary.json`](experiment_summary.json).

> **Headline finding:** Randomization is clean (**SRM p = 0.3389**, **city-mix p = 0.4925**, **pre-period orders p = 0.8257**). Free delivery lifts total night orders/assigned user by **+14.85%** (+0.0966, p = 1.66e-10), driven by **repeat frequency** rather than new-buyer conversion (+0.35 pp, p = 0.3773). However, the lift **completely fades from +36.6% in Week 1 to 0.0% by Week 8** (novelty decay interaction p = 5.37e-14) while destroying margin by **−₹24.75/order** (buyer mean).

---

## 1. SRM, City Mix & Pre-Period Balance Checks

- **Sample Ratio Mismatch (SRM):** 21,098 `free_delivery` (50.23%) vs 20,902 `control` (expected 21,000 / 21,000) → **χ² = 0.9147, p = 0.3389** (PASS; no SRM).
- **City Mix Independence:** **χ² = 2.4062 (df = 3), p = 0.4925** (PASS; balanced across Bengaluru, Mumbai, Gurugram, Hyderabad).
- **Covariate-Adjusted Sensitivity:** Controlling for city, pre-period orders, and signup tenure yields ITT = **+0.0968** (SE = 0.0151, p = 1.49e-10), virtually identical to the unadjusted **+0.0966**.

| Pre-Assignment Check | Free Delivery (n=21,098) | Control (n=20,902) | Diff | 95% CI | p-value | SMD | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| Pre-period orders / user (8w) | 3.4076 | 3.4141 | -0.0065 | [-0.0648, +0.0517] | 0.8257 | -0.0021 | ✅ Balanced |
| Pre-period GMV / user (8w) | ₹1,961.78 | ₹1,972.91 | −₹11.13 | [−₹46.19, +₹23.93] | 0.5337 | -0.0061 | ✅ Balanced |
| Signup tenure at launch (days) | 253.62 | 256.57 | -2.95 | [-5.16, -0.74] | 0.0088 | -0.0256 | ⚠️ Minor (|SMD|<0.03; adjusted ITT unchanged) |

---

## 2. Primary & Secondary Readout (Units of Analysis Clearly Separated)

| Metric | Unit of Analysis | Free Delivery | Control | Diff / Lift | 95% CI | Exact p-value |
|---|---|---:|---:|---:|---:|---:|
| **Night orders / user (Primary ITT)** | Assigned user (42,000) | 0.7467 | 0.6501 | **+0.0966 (+14.85%)** | [+0.0670, +0.1262] | **1.66e-10** |
| All orders / user (ITT) | Assigned user (42,000) | 4.2006 | 4.0714 | +0.1292 (+3.17%) | [+0.0635, +0.1949] | 0.0001 |
| Day orders / user (ITT) | Assigned user (42,000) | 3.4539 | 3.4213 | +0.0326 (+0.95%) | [-0.0260, +0.0912] | 0.2752 |
| **Night buyer conversion (≥1 ord)** | Assigned user (42,000) | 21.53% | 21.18% | +0.35 pp | [-0.43, +1.14] pp | 0.3773 *(n.s.)* |
| Night contribution / assigned user | Assigned user (42,000) | −₹24.58 | −₹5.40 | **−₹19.18** | [−₹20.48, −₹17.87] | 8.73e-180 |
| Night repeat rate (≥2 ord) | Night buyer (4,542 vs 4,426) | 88.11% | 83.26% | **+4.85 pp** | [+3.41, +6.30] pp | 5.15e-11 |
| Night AOV (buyer mean) | Night buyer (4,542 vs 4,426) | ₹473.89 | ₹474.34 | −₹0.45 | [−₹6.45, +₹5.56] | 0.8845 *(n.s.)* |
| Night margin / order (buyer mean) | Night buyer (4,542 vs 4,426) | −₹33.16 | −₹8.41 | **−₹24.75** | [−₹26.36, −₹23.14] | 5.64e-190 |
| Night total margin / buyer | Night buyer (4,542 vs 4,426) | −₹114.17 | −₹25.52 | **−₹88.65** | [−₹93.96, −₹83.35] | 8.22e-222 |
| *Night AOV (order-level descriptive)* | Night order (15,754 vs 13,589) | ₹475.54 | ₹474.54 | +₹0.99 | [−₹4.19, +₹6.18] | 0.7072 *(n.s.)* |
| *Night margin / order (order-level)* | Night order (15,754 vs 13,589) | −₹32.92 | −₹8.31 | **−₹24.61** | [−₹25.85, −₹23.36] | < 1e-300 |

### City-Level ITT Lift (Night Orders / Assigned User)

| City | Free Delivery | Control | Diff | Lift % | 95% CI | p-value |
|---|---:|---:|---:|---:|---:|---:|
| Bengaluru | 0.7359 | 0.6646 | +0.0713 | +10.74% | [+0.0208, +0.1219] | 0.0057 |
| Gurugram | 0.7654 | 0.6280 | +0.1374 | +21.88% | [+0.0665, +0.2083] | 0.0001 |
| Hyderabad | 0.7124 | 0.6449 | +0.0675 | +10.47% | [-0.0017, +0.1367] | 0.0558 |
| Mumbai | 0.7681 | 0.6503 | +0.1178 | +18.12% | [+0.0636, +0.1720] | 2.05e-05 |

---

## 3. Weekly Novelty-Decay Test (User-Week Panel OLS)

Regressing weekly night orders on `free_delivery`, `week_index` (0–7), and `free_delivery × week_index` across all **336,000 user-weeks** (42,000 users × 8 weeks, customer-clustered SEs):
- **Linear-fit Week 1 lift (`treat`):** **+0.0239** orders/user/week (SE = 0.0025, t = 9.43, **p = 4.04e-21**; actual observed W1 lift is +0.0290)
- **Control weekly trend (`week`):** +0.0005/week (SE = 0.0003, t = 1.55, p = 0.1204 — control demand is flat/steady)
- **Novelty decay slope (`treat × week`):** **-0.0034** orders/user/week (SE = 0.0004, t = -7.52, **p = 5.37e-14**)

| Launch Week | Free Orders | Control Orders | Free / User | Control / User | Diff | Lift % | 95% CI | p-value |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Week 1 | 2,287 | 1,659 | 0.1084 | 0.0794 | +0.0290 | +36.57% | [+0.0222, +0.0358] | 5.61e-17 |
| Week 2 | 2,117 | 1,649 | 0.1003 | 0.0789 | +0.0214 | +27.19% | [+0.0149, +0.0280] | 1.31e-10 |
| Week 3 | 2,012 | 1,779 | 0.0954 | 0.0851 | +0.0103 | +12.05% | [+0.0037, +0.0169] | 0.0023 |
| Week 4 | 1,908 | 1,652 | 0.0904 | 0.0790 | +0.0114 | +14.42% | [+0.0051, +0.0177] | 0.0004 |
| Week 5 | 1,863 | 1,675 | 0.0883 | 0.0801 | +0.0082 | +10.19% | [+0.0019, +0.0145] | 0.0112 |
| Week 6 | 1,934 | 1,703 | 0.0917 | 0.0815 | +0.0102 | +12.51% | [+0.0038, +0.0166] | 0.0017 |
| Week 7 | 1,856 | 1,711 | 0.0880 | 0.0819 | +0.0061 | +7.47% | [-0.0003, +0.0125] | 0.0620 |
| Week 8 | 1,777 | 1,761 | 0.0842 | 0.0843 | -0.0000 | -0.03% | [-0.0063, +0.0063] | 0.9940 |

*Key takeaway: Free delivery does NOT create a durable night habit. By Week 8, free-delivery order frequency (0.08423) is identical to control (0.08425, p = 0.994).*

---

## 4. Bonus: Causal Difference-in-Differences Daytime Spillover Check

The earlier descriptive cohort comparison (*Night users: 3.44 day orders vs Day-only: 3.97*) looked like −0.53 orders/user of daytime cannibalization, but suffered from **post-treatment selection bias**.

| Evaluation Method | Group A | Group B | Pre (8w) | Post (8w) | Causal / Diff Estimate | p-value | Conclusion |
|---|---|---|---|---|---|---|---|
| **Causal DiD (Day orders/user)** | Free Delivery (21,098) | Control (20,902) | 3.4076 vs 3.4141 | 3.4539 vs 3.4213 | **DiD = +0.0392** (95% CI [-0.0109, +0.0893]) | 0.1252 | **No cannibalization / no halo** |
| **Causal DiD (Day GMV/user)** | Free Delivery (21,098) | Control (20,902) | ₹1,961.8 vs ₹1,972.9 | ₹1,991.3 vs ₹1,963.9 | **DiD = +₹38.53** (95% CI [+₹6.49, +₹70.56]) | 0.0184 | **No cannibalization (+1.9% GMV shift)** |
| *Pre-trend check (Weeks 1–8 pre)* | Free Delivery | Control | — | — | Slope diff = -0.0021/wk | 0.0325 | Negligible (−0.5% of weekly mean) |
| *Why naive cut misled* | Night users (8,968) | Day-only (28,612) | 3.45 vs 3.73 | 3.44 vs 3.97 | Selection gap pre-launch = −0.28 | — | Post-hoc conditioning artifact |

---

## 5. Bonus: Enhanced 4-Week Night Demand Forecast (Weeks 9–12) & DOW Seasonality

Because free-delivery orders decay at **−61.36 orders/week** (p = 0.0017) while control orders are **steady/slightly rising (+9.75/week, p = 0.228)**, a naive OLS on blended totals understates steady-state demand after ending free delivery:

| Forecast Week (IST) | Blended 8w OLS (Status Quo) | Blended 95% PI | Control Steady-State (Scaled to 42k) | Control-Scaled 95% PI |
|---|---:|---:|---:|---:|
| Week 9 | **3,436** | [3,162, 3,710] | **3,501** | [3,208, 3,795] |
| Week 10 | **3,384** | [3,091, 3,678] | **3,521** | [3,207, 3,835] |
| Week 11 | **3,332** | [3,017, 3,648] | **3,541** | [3,203, 3,878] |
| Week 12 | **3,281** | [2,942, 3,620] | **3,560** | [3,197, 3,923] |

- **4-Week Total (Weeks 9–12):** Blended OLS = **13,433** orders (slope -51.6/wk, p = 0.0091) vs Control Steady-State (scaled `2.009×`) = **14,123** orders (8-week mean = **3,413/wk**, slope +19.6/wk, p = 0.2281).

### Day-of-Week (DOW) Night Seasonality (56 Nights = 8 Mon–Sun Cycles)

| Day of Week | Avg Night Orders (All) | All-Night Index | Avg Control Orders | Control Scaled (42k) | Control Index |
|---|---:|---:|---:|---:|---:|
| Monday | 516.8 | 0.986 | 243.8 | 489.8 | 1.004 |
| Tuesday | 530.0 | 1.011 | 239.9 | 482.0 | 0.989 |
| Wednesday | 538.5 | 1.028 | 246.9 | 496.1 | 1.017 |
| Thursday | 509.5 | 0.972 | 237.1 | 476.5 | 0.977 |
| Friday | 526.2 | 1.004 | 239.5 | 481.2 | 0.987 |
| Saturday | 520.8 | 0.994 | 247.2 | 496.8 | 1.019 |
| Sunday | 526.1 | 1.004 | 244.2 | 490.8 | 1.007 |

*Night demand is remarkably stable across the week (±2.8% around 524/night all-arm; ±2.3% around 242/night control), supporting uniform night rider staffing.*
