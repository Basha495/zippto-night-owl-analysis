# CFO Memo | Zippto Night Owl

## Decision: End blanket free delivery and consolidate Gurugram & Hyderabad to 2 night stores each

Do **not** shut down Night Owl outright. Ending the ₹25 delivery-fee waiver and consolidating the two low-density cities (4 → 2 night-enabled stores each) turns an **8-week loss of −₹631.5k** into an estimated **+₹95k profit** (and **+₹359k** with ₹10/order rider batching) while preserving night service and repeat habits across all four cities.

### Three pieces of evidence

1. **Two cities already make money without the free-delivery subsidy.** Blended night contribution is **−₹21.52/order** (vs **+₹97.17** by day), driven by ₹70.23/order allocated fixed store cost (₹2,300 × 896 store-nights = ₹2.06M), ₹58 rider cost, and ₹7 packaging. But in the **Control (`₹25` fee)** arm, **Bengaluru earns +₹10.66/order (+₹50.4k)** and **Mumbai earns +₹4.52/order (+₹18.4k)**. **84%** of the total loss (−₹529k of −₹631.5k) comes from **Gurugram (−₹37.29/ord control)** and **Hyderabad (−₹38.57/ord control)** running ~23 orders/store-night vs a **37.0 orders/store-night** break-even bar.
2. **Free delivery lifts frequency temporarily but destroys unit economics.** Assigned users placed **0.747** night orders vs **0.650** in control (+14.85%, 95% CI +0.067 to +0.126), with no clear lift in buyer conversion (21.53% vs 21.18%) or AOV. The waiver raises break-even from **37.0 → 61.9 orders/store-night** (+67%), slashes order margin by **~₹25/order**, and fades to zero lift by week 8 (**0.084 vs 0.084**). Stacking `NIGHT15` promos on free delivery plunges orders to **−₹45.23/order**.
3. **Headline SLA hides slower night deliveries, and causal daytime spillover is not supported.** Night on-time % (**80.31%**) beats Day (**66.58%**) *solely* because 100% of night orders get a **15-minute SLA promise vs 10 minutes by day** — actual night delivery averages **12.51 min** (+3.39 min slower; only **28.35%** arrive within 10 min). In a causal Difference-in-Differences test (`free_delivery` vs `control`, n = 42,000), daytime orders show no significant spillover (**+0.039 orders/user, p = 0.1252**).

### Action plan & risks

| Step | Owner | Expected 8-Week Impact |
|---|---|---|
| 1. End blanket free delivery; cap `NIGHT15` promo stacking | Growth / Pricing | Removes ₹25/order fee bleed (`−₹631.5k → −₹237.7k` flat vol) |
| 2. Consolidate Gurugram & Hyderabad from 4 → 2 night stores | Ops | Lifts density ~23 → ~46 orders/store-night (**+₹95.2k** at −10% vol) |
| 3. Pilot night rider batching (`₹58 → ₹48/order`) | Logistics | Adds **+₹264k** (**+₹359.3k total**) if 15-min SLA holds |

**Key risks:** Only 8 post-launch weeks are observed. A naive blended OLS trends downward (`3,436 → 3,281/wk`) only because free delivery's novelty spike fades; control-arm steady-state demand (scaled to 42k users) holds steady near **3,413–3,560 orders/wk**. Consolidating stores in Gurugram/Hyderabad extends rider radius — gate rollout on holding `p90` delivery time ≤ 17 min and refund rate ≤ 3%. **Metric note:** `contribution = 0.22 × (GMV − discount) + delivery fee − rider − packaging (₹7) − allocated store cost (₹2,300 × 56 nights per enabled store; verified 0 zero-order store-nights)`.
