# M2 Unit Economics Deep Dive — Zippto Night Owl

Reproduced by [`unit_economics.py`](unit_economics.py) → [`unit_economics_summary.json`](unit_economics_summary.json) and [`store_economics_aggregate.csv`](store_economics_aggregate.csv) (publish-safe, zero customer/order/rider IDs).

> **Headline finding:** Night delivery is **not** structurally broken in every city. Without the free-delivery subsidy (`₹25` fee = control arm), **Bengaluru (`+₹10.66/order`) and Mumbai (`+₹4.52/order`) are already contribution-positive.** **84%** of the entire 8-week night loss (`−₹529.3k` of `−₹631.5k`) comes from **Gurugram** and **Hyderabad**, where 4 dark stores per city run at only `~23 orders/store-night` against a `~37 orders/store-night` break-even bar.

---

## 1. Margin Build-Up by Hour Band (Post-Launch, 28 Sep–22 Nov 2026 IST)

Formula (`cost_sheet.json`): `net_revenue = 0.22 × (GMV − discount) + delivery_fee`; `contribution = net_revenue − rider_cost − packaging (₹7) − allocated night store cost`.

| Hour Band (IST) | Orders | Avg GMV | Discount | 22% Net Goods Rev | Delivery Fee | Total Net Rev | Rider Cost | Pkg | Store Fixed / Ord | **Contribution / Ord** | Total P&L (56 Days) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **00:00–03:59 Night** | 29,343 | ₹475.08 | ₹10.84 | ₹102.13 | ₹11.58 | ₹113.71 | ₹58.00 | ₹7.00 | ₹70.23 | **−₹21.52** | **−₹631,513** |
| **04:00–05:59 Early AM** | 0 | — | — | — | — | — | ₹42.00 | — | — | *(stores closed)* | ₹0 |
| **06:00–21:59 Core Day** | 129,727 | ₹575.28 | ₹11.73 | ₹123.98 | ₹15.00 | ₹138.98 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹97.98** | **+₹12,710,941** |
| **22:00–23:59 Late Eve** | 14,656 | ₹575.48 | ₹11.74 | ₹124.02 | ₹15.00 | ₹139.02 | ₹42.00 | ₹7.00 | ₹0.00 | **+₹90.02** | **+₹1,319,373** |

*Night consumes 100% of the `₹2,060,800` fixed store cost (16 night-enabled stores × 56 launch nights × ₹2,300/night). Daytime (`06–23`) generates **+₹14.03M** contribution across 144,383 orders (`+₹97.17/order`).*

### Contribution Margin by Intraday Slot & City (₹ / Order)

| Hour Slot (IST) | Bengaluru | Mumbai | Gurugram | Hyderabad | All Cities |
|---|---:|---:|---:|---:|---:|
| 00:00–02:00 | −₹1.96 | −₹9.26 | −₹51.11 | −₹52.31 | **−₹21.48** |
| 02:00–04:00 | −₹1.28 | −₹9.81 | −₹49.54 | −₹51.72 | **−₹21.62** |
| **All Night** | **−₹1.77** | **−₹9.41** | **−₹50.65** | **−₹52.14** | **−₹21.52** |
| 04:00–12:00 | ₹97.70 | ₹97.62 | ₹98.12 | ₹96.94 | **₹97.61** |
| 12:00–17:00 | ₹99.50 | ₹98.39 | ₹99.33 | ₹98.11 | **₹98.88** |
| 17:00–22:00 | ₹96.97 | ₹97.74 | ₹98.04 | ₹97.99 | **₹97.58** |
| 22:00–24:00 | ₹88.85 | ₹90.41 | ₹90.26 | ₹91.37 | **₹90.02** |
| **All Day** | **₹96.98** | **₹97.14** | **₹97.63** | **₹97.14** | **₹97.17** |

*Caveat: because each store's ₹2,300/night shift cost is spread evenly across its launch-period night orders, this table should **not** be used to rank busy vs quiet individual night hours (e.g., 00–02 vs 02–04).*

---

## 2. City × Experiment Arm (Night Orders Only)

Splitting out the free-delivery subsidy (`₹0` vs `₹25` fee) completely changes the city conclusion:

| City | Arm | Night Orders | Avg GMV | Delivery Fee | Net Rev | Store Fixed / Ord | **Contribution / Ord** | Total P&L (56 Nights) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Bengaluru** | Control (`₹25`) | 4,731 | ₹473.65 | ₹25.00 | ₹126.83 | ₹51.17 | **+₹10.66** | **+₹50,432** |
| **Bengaluru** | Free Delivery (`₹0`) | 5,339 | ₹480.58 | ₹0.00 | ₹103.37 | ₹51.15 | **−₹12.78** | −₹68,248 |
| **Mumbai** | Control (`₹25`) | 4,067 | ₹474.24 | ₹25.00 | ₹126.93 | ₹57.42 | **+₹4.52** | **+₹18,368** |
| **Mumbai** | Free Delivery (`₹0`) | 4,906 | ₹471.86 | ₹0.00 | ₹101.47 | ₹57.42 | **−₹20.95** | −₹102,790 |
| **Gurugram** | Control (`₹25`) | 2,385 | ₹470.52 | ₹25.00 | ₹126.08 | ₹98.37 | **−₹37.29** | −₹88,944 |
| **Gurugram** | Free Delivery (`₹0`) | 2,854 | ₹472.12 | ₹0.00 | ₹101.49 | ₹98.31 | **−₹61.82** | −₹176,436 |
| **Hyderabad** | Control (`₹25`) | 2,406 | ₹480.80 | ₹25.00 | ₹128.28 | ₹101.85 | **−₹38.57** | −₹92,798 |
| **Hyderabad** | Free Delivery (`₹0`) | 2,655 | ₹475.86 | ₹0.00 | ₹102.31 | ₹101.75 | **−₹64.44** | −₹171,098 |

---

## 3. Break-Even Orders per Store-Night

Fixed cost = **₹2,300/store-night**. Contribution **before** fixed store cost = `0.22 × (GMV − discount) + fee − ₹58 rider − ₹7 packaging`.

| City | Actual Orders / Store-Night | Pre-Fixed CM (Blended) | Break-Even (Blended) | Break-Even (`₹25` Fee) | Break-Even (`₹0` Fee) | Gap at `₹25` Fee |
|---|---:|---:|---:|---:|---:|---:|
| **Bengaluru** (4 stores) | **45.0** | ₹49.39 | 46.6 | **36.7** | 61.1 | **+8.2 / night** ✅ |
| **Mumbai** (4 stores) | **40.1** | ₹48.01 | 47.9 | **37.3** | 62.7 | **+2.8 / night** ✅ |
| **Gurugram** (4 stores) | **23.4** | ₹47.68 | 48.2 | **37.5** | 63.4 | −14.1 / night ❌ |
| **Hyderabad** (4 stores) | **22.6** | ₹49.65 | 46.3 | **36.6** | 60.9 | −14.0 / night ❌ |
| **All Cities (16 stores)** | **32.7** | ₹48.71 | **47.2** | **37.0** | **61.9** | −4.3 / night |

*Key insight: Free delivery raises the break-even bar from **37.0 → 61.9 orders/store-night** (+67%!), making profitability impossible in every city. Ending free delivery immediately makes Bengaluru and Mumbai profitable, and halving Gurugram & Hyderabad from 4 → 2 night-enabled dark stores raises them to ~45–47 orders/store-night — clearing break-even even with modest volume loss.*

---

## 4. Store-Level Night Matrix (All 16 Night-Enabled Stores)

Zero-order store-nights = **0** across all `16 × 56 = 896` store-nights. Only **1 store (`SBEN01`)** breaks even on a blended basis today.

| Store | City | Orders | Orders / Night | Fixed / Ord | Margin / Ord (Blended) | Total P&L (56n) | Break-Even (Blended) | Break-Even (`₹25` Fee) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| SBEN01 | Bengaluru | 2,588 | 46.2 | ₹49.77 | **+₹0.25** | +₹637 | 46.0 | 36.2 |
| SBEN03 | Bengaluru | 2,471 | 44.1 | ₹52.12 | −₹2.28 | −₹5,644 | 46.1 | 36.5 |
| SBEN00 | Bengaluru | 2,517 | 44.9 | ₹51.17 | −₹2.36 | −₹5,953 | 47.1 | 37.3 |
| SBEN02 | Bengaluru | 2,494 | 44.5 | ₹51.64 | −₹2.75 | −₹6,856 | 47.0 | 36.9 |
| SMUM02 | Mumbai | 2,311 | 41.3 | ₹55.73 | −₹6.29 | −₹14,538 | 46.5 | 36.4 |
| SMUM01 | Mumbai | 2,248 | 40.1 | ₹57.30 | −₹9.78 | −₹21,990 | 48.4 | 37.7 |
| SMUM00 | Mumbai | 2,169 | 38.7 | ₹59.38 | −₹10.07 | −₹21,833 | 46.6 | 36.5 |
| SMUM03 | Mumbai | 2,245 | 40.1 | ₹57.37 | −₹11.61 | −₹26,061 | 50.3 | 38.8 |
| SHYD03 | Hyderabad | 1,298 | 23.2 | ₹99.23 | −₹48.53 | −₹62,992 | 45.4 | 35.6 |
| SGUR02 | Gurugram | 1,308 | 23.4 | ₹98.47 | −₹49.11 | −₹64,235 | 46.6 | 36.6 |
| SGUR03 | Gurugram | 1,322 | 23.6 | ₹97.43 | −₹50.14 | −₹66,292 | 48.6 | 37.7 |
| SGUR01 | Gurugram | 1,340 | 23.9 | ₹96.12 | −₹50.33 | −₹67,437 | 50.2 | 38.6 |
| SHYD01 | Hyderabad | 1,263 | 22.6 | ₹101.98 | −₹52.31 | −₹66,070 | 46.3 | 36.6 |
| SGUR00 | Gurugram | 1,269 | 22.7 | ₹101.50 | −₹53.13 | −₹67,417 | 47.5 | 37.2 |
| SHYD00 | Hyderabad | 1,260 | 22.5 | ₹102.22 | −₹53.82 | −₹67,813 | 47.5 | 37.9 |
| SHYD02 | Hyderabad | 1,240 | 22.1 | ₹103.87 | −₹54.05 | −₹67,021 | 46.2 | 36.5 |

---

## 5. The On-Time % Paradox (SLA Audit)

Headline on-time % looks dramatically better at night (**80.31% vs 66.58%**). Checking `promised_minutes` flips the story completely:

| Band | Promised SLA | Share of Orders | On-Time % (vs Own SLA) | **Within 10 min** | Mean Delivered | p50 | p90 | p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Day** | **10 min** | 100% (144,383) | 66.58% | **66.58%** | **9.12 min** | 9.0 | 14.0 | 17.0 |
| **Night** | **15 min** | 100% (29,343) | **80.31%** | **28.35%** | **12.51 min** | 13.0 | 17.0 | 21.0 |

**Night deliveries actually take +3.39 minutes LONGER on average** — they look "more on time" solely because **100% of night orders receive a 50% looser SLA promise (15 min vs 10 min)**. Against a 10-minute yardstick, only **28.35%** of night orders arrive on time. *(Crucial caveat: if consolidating dark stores in Gurugram/Hyderabad, monitor delivery time p90 closely so longer rider distances don't erode the 15-minute SLA.)*

---

## 6. Promo Stacking & Refund Sensitivity

- **Double-subsidy trap (`NIGHT15` + Free Delivery):** `NIGHT15` (`~₹60` avg discount) runs on **5,317** night orders (18.1%). Stacked with free delivery (2,837 orders), contribution plunges to **−₹45.23/order** (−₹128.3k loss from just 9.7% of night volume!). Even in control, `NIGHT15` orders lose **−₹18.98/order** vs −₹5.93 for non-promo control orders.
- **Post-refund sensitivity:** `cost_sheet.json` computes net revenue on delivered GMV before refunds. Deducting the 22% goods margin lost on refunded GMV lowers **Night margin by −₹2.84/order** (`−₹21.52 → −₹24.36`) and **Day margin by −₹2.29/order** (`₹97.17 → ₹94.88`). Non-resalable spoilage would push both lower.

---

## 7. Turnaround Scenarios (56-Night / 8-Week P&L)

| Scenario | Night Stores | Projected Orders | Fixed Store Cost | **56-Night P&L** | **Margin / Ord** | Swing vs Status Quo |
|---|---:|---:|---:|---:|---:|---:|
| Status quo (50% free delivery) | 16 | 29,343 | ₹2,060,800 | **−₹631,513** | −₹21.52 | — |
| End free delivery only (`₹25` fee, flat vol) | 16 | 29,343 | ₹2,060,800 | −₹237,663 | −₹8.10 | +₹393,850 |
| End free delivery only (`₹25` fee, −6.9% vol) | 16 | 27,318 | ₹2,060,800 | −₹363,460 | −₹13.30 | +₹268,053 |
| End free del + pause GUR/HYD (−6.9% vol) | 8 | 17,729 | ₹1,030,400 | **+₹72,172** | +₹4.07 | +₹703,685 |
| **End free del + halve GUR/HYD (−10% vol)** | **12** | **26,409** | **₹1,545,600** | **+₹95,223** | **+₹3.61** | **+₹726,736** |
| **Full lever: ₹25 + 12 st + ₹48 rider (−10% vol)** | **12** | **26,409** | **₹1,545,600** | **+₹359,310** | **+₹13.61** | **+₹990,823** |
| Shut down all nights | 0 | 0 | ₹0 | ₹0 | ₹0.00 | +₹631,513 |

*Recommendation: Do **not** kill nights outright — ending free delivery and consolidating Gurugram/Hyderabad from 4 → 2 night-enabled dark stores swings Night Owl **~+₹727k** into profitability even under a conservative −10% volume haircut, while preserving service and repeat habit in all 4 cities.*
