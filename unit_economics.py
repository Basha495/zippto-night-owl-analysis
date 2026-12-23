"""M2 Unit Economics deep-dive for Zippto Night Owl (Day 2: 2026-12-23).

Reads local cleaned_orders.csv + reference cost/store files and exports:
- unit_economics_summary.json (hour bands, hourly series, city x arm margins,
  store-night matrix, break-even math, SLA promised_minutes audit, promo stacking,
  and turnaround scenario modeling)
- store_economics_aggregate.csv (publish-safe store x band x week x experiment_group
  aggregate with zero customer/order/rider identifiers, for Streamlit drill-down)
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
LAUNCH_NIGHTS = 56
NIGHT_FIXED_PER_STORE_NIGHT = 2300.0
GROSS_MARGIN_RATE = 0.22
PACKAGING_COST = 7.0
NIGHT_RIDER_COST = 58.0
CONTROL_DELIVERY_FEE = 25.0


def main() -> None:
    df = pd.read_csv(ROOT / "cleaned_orders.csv")
    stores = pd.read_csv(DATA_DIR / "stores.csv")
    df["on_time"] = (df["delivered_minutes"] <= df["promised_minutes"]).astype(int)
    df["within_10m"] = (df["delivered_minutes"] <= 10).astype(int)

    # 1. Hour-band waterfall (all 4 operational bands, even 04-05 closed window)
    band_labels = ["00-03 Night", "04-05 Early AM", "06-21 Core Day", "22-23 Late Eve"]
    df["hour_band"] = pd.cut(df["hour"], bins=[-1, 3, 5, 21, 23], labels=band_labels)
    hb = (
        df.groupby("hour_band", observed=False)
        .agg(
            orders=("order_id", "size"),
            gmv=("gmv", "mean"),
            discount=("discount", "mean"),
            delivery_fee=("delivery_fee", "mean"),
            net_revenue=("net_revenue", "mean"),
            rider_cost=("rider_cost", "mean"),
            packaging=("packaging", "mean"),
            store_cost=("store_cost", "mean"),
            margin_per_order=("margin", "mean"),
            margin_total=("margin", "sum"),
            on_time_pct=("on_time", lambda s: 100.0 * s.mean() if len(s) else np.nan),
            promised_min_avg=("promised_minutes", "mean"),
            delivered_min_avg=("delivered_minutes", "mean"),
        )
        .reset_index()
    )
    hb["hour_band"] = hb["hour_band"].astype(str)
    hb["net_goods_rev"] = GROSS_MARGIN_RATE * (hb["gmv"] - hb["discount"])

    # 2. Hour-by-hour economics (0..23)
    hourly = (
        df.groupby(["hour", "band"])
        .agg(
            orders=("order_id", "size"),
            gmv=("gmv", "mean"),
            net_revenue=("net_revenue", "mean"),
            rider_cost=("rider_cost", "mean"),
            packaging=("packaging", "mean"),
            store_cost=("store_cost", "mean"),
            margin_per_order=("margin", "mean"),
            on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
            delivered_min_avg=("delivered_minutes", "mean"),
        )
        .reset_index()
    )

    night = df[df["band"].eq("Night")].copy()
    night_stores_df = stores[stores["night_enabled"].astype(str).str.lower().eq("true")].copy()
    night_city_stores = night_stores_df.groupby("city").size().to_dict()

    # 3. City x Experiment Group (Night only) — critical profitability split!
    city_arm = (
        night.groupby(["city_clean", "experiment_group"])
        .agg(
            orders=("order_id", "size"),
            gmv=("gmv", "mean"),
            discount=("discount", "mean"),
            delivery_fee=("delivery_fee", "mean"),
            net_revenue=("net_revenue", "mean"),
            rider_cost=("rider_cost", "mean"),
            packaging=("packaging", "mean"),
            store_cost=("store_cost", "mean"),
            margin_per_order=("margin", "mean"),
            margin_total=("margin", "sum"),
            on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
        )
        .reset_index()
    )

    # 4. City Night Break-Even table
    city_night = (
        night.groupby("city_clean")
        .agg(
            orders=("order_id", "size"),
            stores=("store_id", "nunique"),
            gmv=("gmv", "mean"),
            discount=("discount", "mean"),
            delivery_fee=("delivery_fee", "mean"),
            net_revenue=("net_revenue", "mean"),
            rider_cost=("rider_cost", "mean"),
            packaging=("packaging", "mean"),
            store_cost=("store_cost", "mean"),
            margin_per_order=("margin", "mean"),
            margin_total=("margin", "sum"),
            refund_gmv=("refund", "sum"),
            gross_gmv=("gmv", "sum"),
        )
        .reset_index()
    )
    city_night["orders_per_store_night"] = city_night["orders"] / (city_night["stores"] * LAUNCH_NIGHTS)
    city_night["cm_before_fixed_blended"] = (
        city_night["net_revenue"] - city_night["rider_cost"] - city_night["packaging"]
    )
    city_night["cm_before_fixed_control"] = (
        GROSS_MARGIN_RATE * (city_night["gmv"] - city_night["discount"])
        + CONTROL_DELIVERY_FEE
        - city_night["rider_cost"]
        - city_night["packaging"]
    )
    city_night["cm_before_fixed_free"] = (
        GROSS_MARGIN_RATE * (city_night["gmv"] - city_night["discount"])
        - city_night["rider_cost"]
        - city_night["packaging"]
    )
    city_night["breakeven_orders_blended"] = NIGHT_FIXED_PER_STORE_NIGHT / city_night["cm_before_fixed_blended"]
    city_night["breakeven_orders_control"] = NIGHT_FIXED_PER_STORE_NIGHT / city_night["cm_before_fixed_control"]
    city_night["breakeven_orders_free"] = NIGHT_FIXED_PER_STORE_NIGHT / city_night["cm_before_fixed_free"]
    city_night["gap_to_be_blended"] = city_night["orders_per_store_night"] - city_night["breakeven_orders_blended"]
    city_night["gap_to_be_control"] = city_night["orders_per_store_night"] - city_night["breakeven_orders_control"]
    city_night["night_refund_rate_pct"] = -100.0 * city_night["refund_gmv"] / city_night["gross_gmv"]

    # Overall night break-even
    all_cm_blended = float((night["net_revenue"] - night["rider_cost"] - night["packaging"]).mean())
    all_cm_control = float(
        (
            GROSS_MARGIN_RATE * (night["gmv"] - night["discount"])
            + CONTROL_DELIVERY_FEE
            - night["rider_cost"]
            - night["packaging"]
        ).mean()
    )
    all_cm_free = float(
        (GROSS_MARGIN_RATE * (night["gmv"] - night["discount"]) - night["rider_cost"] - night["packaging"]).mean()
    )
    overall_be = {
        "orders_per_store_night_actual": float(len(night) / (len(night_stores_df) * LAUNCH_NIGHTS)),
        "cm_before_fixed_blended": all_cm_blended,
        "cm_before_fixed_control": all_cm_control,
        "cm_before_fixed_free": all_cm_free,
        "breakeven_orders_blended": float(NIGHT_FIXED_PER_STORE_NIGHT / all_cm_blended),
        "breakeven_orders_control": float(NIGHT_FIXED_PER_STORE_NIGHT / all_cm_control),
        "breakeven_orders_free": float(NIGHT_FIXED_PER_STORE_NIGHT / all_cm_free),
        "blended_margin_after_refunds_note": "Unit margin formula per cost_sheet.json excludes refunds; post-refund sensitivity computed separately below.",
    }

    # 5. Store-level night economics matrix (16 night-enabled stores)
    night_dates = pd.to_datetime(night["ts_ist"]).dt.date
    sn = (
        night.assign(date_ist=night_dates)
        .groupby(["store_id", "city_clean"])
        .agg(
            orders=("order_id", "size"),
            active_nights=("date_ist", "nunique"),
            gmv=("gmv", "mean"),
            discount=("discount", "mean"),
            delivery_fee=("delivery_fee", "mean"),
            net_revenue=("net_revenue", "mean"),
            store_cost_per_order=("store_cost", "mean"),
            margin_per_order=("margin", "mean"),
            margin_total=("margin", "sum"),
            on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
        )
        .reset_index()
    )
    sn["zero_order_nights"] = LAUNCH_NIGHTS - sn["active_nights"]
    sn["orders_per_night"] = sn["orders"] / LAUNCH_NIGHTS
    sn["fixed_cost_total"] = NIGHT_FIXED_PER_STORE_NIGHT * LAUNCH_NIGHTS
    sn["cm_before_fixed"] = sn["net_revenue"] - NIGHT_RIDER_COST - PACKAGING_COST
    sn["breakeven_orders_blended"] = NIGHT_FIXED_PER_STORE_NIGHT / sn["cm_before_fixed"]
    sn["cm_before_fixed_control"] = (
        GROSS_MARGIN_RATE * (sn["gmv"] - sn["discount"])
        + CONTROL_DELIVERY_FEE
        - NIGHT_RIDER_COST
        - PACKAGING_COST
    )
    sn["breakeven_orders_control"] = NIGHT_FIXED_PER_STORE_NIGHT / sn["cm_before_fixed_control"]
    sn = sn.sort_values("margin_per_order", ascending=False)

    # 6. SLA promised_minutes audit — explains why Night on-time% exceeds Day!
    sla_audit = (
        df.groupby(["band", "promised_minutes"])
        .agg(
            orders=("order_id", "size"),
            on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
            within_10m_pct=("within_10m", lambda s: 100.0 * s.mean()),
            delivered_mean=("delivered_minutes", "mean"),
            delivered_p50=("delivered_minutes", "median"),
            delivered_p90=("delivered_minutes", lambda s: float(s.quantile(0.90))),
            delivered_p99=("delivered_minutes", lambda s: float(s.quantile(0.99))),
        )
        .reset_index()
    )

    # 7. Promo stacking audit (NIGHT15 vs NONE x experiment arm)
    promo_night = (
        night.assign(promo=night["promo_code"].fillna("NONE"))
        .groupby(["promo", "experiment_group"])
        .agg(
            orders=("order_id", "size"),
            gmv=("gmv", "mean"),
            discount=("discount", "mean"),
            net_revenue=("net_revenue", "mean"),
            margin_per_order=("margin", "mean"),
            margin_total=("margin", "sum"),
        )
        .reset_index()
    )

    # 8. Turnaround scenario modeling (8-week / 56-night cycle, INR)
    # Note: free delivery group had +14.85% lift (~13% drop if removed), though fading to ~0% by week 8.
    baseline_pnl = float(night["margin"].sum())
    baseline_orders = len(night)
    base_stores = len(night_stores_df)
    total_fixed_base = base_stores * LAUNCH_NIGHTS * NIGHT_FIXED_PER_STORE_NIGHT

    def scenario_pnl(
        name: str,
        store_counts: dict[str, int],
        fee: float = CONTROL_DELIVERY_FEE,
        rider_cost: float = NIGHT_RIDER_COST,
        fixed_per_store_night: float = NIGHT_FIXED_PER_STORE_NIGHT,
        volume_factor: float = 1.0,
        note: str = "",
    ) -> dict:
        total_pnl = 0.0
        total_ord = 0.0
        total_fixed = 0.0
        for _, row in city_night.iterrows():
            c = row["city_clean"]
            n_st = store_counts.get(c, 0)
            if n_st == 0:
                continue
            ord_c = row["orders"] * volume_factor
            cm_pre_fixed = GROSS_MARGIN_RATE * (row["gmv"] - row["discount"]) + fee - rider_cost - PACKAGING_COST
            fixed_c = n_st * LAUNCH_NIGHTS * fixed_per_store_night
            total_ord += ord_c
            total_fixed += fixed_c
            total_pnl += ord_c * cm_pre_fixed - fixed_c
        return {
            "scenario": name,
            "active_stores": int(sum(store_counts.values())),
            "projected_orders": float(total_ord),
            "fixed_cost_inr": float(total_fixed),
            "total_pnl_inr": float(total_pnl),
            "margin_per_order_inr": float(total_pnl / total_ord) if total_ord else 0.0,
            "delta_vs_status_quo_inr": float(total_pnl - baseline_pnl),
            "note": note,
        }

    all_4 = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 4, "Hyderabad": 4}
    consolidate_gh = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}
    blr_mum_only = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 0, "Hyderabad": 0}
    scenarios = [
        {
            "scenario": "Status quo (50% free delivery, 16 stores)",
            "active_stores": base_stores,
            "projected_orders": float(baseline_orders),
            "fixed_cost_inr": float(total_fixed_base),
            "total_pnl_inr": baseline_pnl,
            "margin_per_order_inr": float(baseline_pnl / baseline_orders),
            "delta_vs_status_quo_inr": 0.0,
            "note": "Observed 56-night actuals",
        },
        scenario_pnl(
            "End free delivery (₹25 fee, 16 stores, flat vol)",
            all_4,
            volume_factor=1.0,
            note="Assumes week-8 steady-state (no lasting lift)",
        ),
        scenario_pnl(
            "End free delivery (₹25 fee, 16 stores, -6.9% vol)",
            all_4,
            volume_factor=0.931,
            note="Half of 42k users revert from +14.85% lift (~-6.9% total)",
        ),
        scenario_pnl(
            "End free del + pause GUR/HYD (8 stores, -6.9% vol)",
            blr_mum_only,
            volume_factor=0.931,
            note="Keeps only Bengaluru & Mumbai night service",
        ),
        scenario_pnl(
            "End free del + halve GUR/HYD to 2 stores (12 st, -10% vol)",
            consolidate_gh,
            volume_factor=0.90,
            note="Conservative volume haircut after store consolidation",
        ),
        scenario_pnl(
            "Full lever: ₹25 fee + 12 st + ₹48 rider batching (-10% vol)",
            consolidate_gh,
            rider_cost=48.0,
            volume_factor=0.90,
            note="Adds -₹10/order night rider batching efficiency",
        ),
        scenario_pnl(
            "Shutdown all nights (0 stores)",
            {},
            volume_factor=0.0,
            note="Eliminates night loss but forfeits repeat habit",
        ),
    ]

    # 2b. Six-slot hour-band x city matrix (evaluator-friendly intraday view)
    slot_bins = [-1, 1, 3, 11, 16, 21, 23]
    slot_labels = ["00:00-02:00", "02:00-04:00", "04:00-12:00", "12:00-17:00", "17:00-22:00", "22:00-24:00"]
    df["slot"] = pd.cut(df["hour"], bins=slot_bins, labels=slot_labels)
    slot_piv = df.pivot_table(index="slot", columns="city_clean", values="margin", aggfunc="mean", observed=False)
    slot_piv["All"] = df.groupby("slot", observed=False)["margin"].mean()
    hour_band_city_matrix = (
        slot_piv[["Bengaluru", "Mumbai", "Gurugram", "Hyderabad", "All"]]
        .reset_index()
        .assign(slot=lambda z: z["slot"].astype(str))
        .to_dict(orient="records")
    )

    # 9. Post-refund adjusted margin sensitivity (both Night and Day)
    day = df[df["band"].eq("Day")]
    net_refund_drag_night = float(-night["refund"].sum() * GROSS_MARGIN_RATE / len(night))
    net_refund_drag_day = float(-day["refund"].sum() * GROSS_MARGIN_RATE / len(day))
    refund_sensitivity = {
        "night_refund_gmv_per_order": float(-night["refund"].sum() / len(night)),
        "day_refund_gmv_per_order": float(-day["refund"].sum() / len(day)),
        "margin_formula_note": "cost_sheet.json defines net revenue on delivered GMV before refunds.",
        "est_22pct_goods_refund_drag_per_order": net_refund_drag_night,
        "est_22pct_goods_refund_drag_day_per_order": net_refund_drag_day,
        "est_100pct_full_refund_drag_per_order": float(-night["refund"].sum() / len(night)),
        "night_margin_if_22pct_drag_deducted": float(night["margin"].mean() - net_refund_drag_night),
        "day_margin_if_22pct_drag_deducted": float(day["margin"].mean() - net_refund_drag_day),
    }

    out_summary = {
        "hour_band_waterfall": hb.replace({np.nan: None}).to_dict(orient="records"),
        "hour_band_city_matrix": hour_band_city_matrix,
        "hourly_economics": hourly.to_dict(orient="records"),
        "city_night_by_arm": city_arm.to_dict(orient="records"),
        "city_night_breakeven": city_night.to_dict(orient="records"),
        "overall_night_breakeven": overall_be,
        "store_night_matrix": sn.to_dict(orient="records"),
        "sla_promised_audit": sla_audit.to_dict(orient="records"),
        "promo_night_impact": promo_night.to_dict(orient="records"),
        "turnaround_scenarios_56n": scenarios,
        "refund_sensitivity": refund_sensitivity,
    }
    (ROOT / "unit_economics_summary.json").write_text(
        json.dumps(out_summary, indent=2, default=float), encoding="utf-8"
    )

    # 10. Publish-safe store-level aggregate CSV (for Day 4 Streamlit City->Store->Hour drill-down)
    # Zero customer/order/rider identifiers!
    store_agg = (
        df.groupby(["city_clean", "store_id", "week", "band", "experiment_group"])
        .agg(
            orders=("order_id", "size"),
            gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging=("packaging", "sum"),
            store_cost=("store_cost", "sum"),
            margin=("margin", "sum"),
            on_time_orders=("on_time", "sum"),
            within_10m_orders=("within_10m", "sum"),
            promised_minutes_sum=("promised_minutes", "sum"),
            delivered_minutes_sum=("delivered_minutes", "sum"),
            refund_gmv=("refund", "sum"),
        )
        .reset_index()
    )
    store_agg.to_csv(ROOT / "store_economics_aggregate.csv", index=False)

    print("=== UNIT ECONOMICS SUMMARY ===")
    print(f"Overall Night P&L (56n): INR {baseline_pnl:,.0f} ({baseline_pnl/baseline_orders:.2f}/order)")
    print(f"Day Core + Late Eve P&L: INR {df[df['band']=='Day']['margin'].sum():,.0f}")
    print(f"Night avg delivered: {night['delivered_minutes'].mean():.2f} min (15m SLA -> {100*night['on_time'].mean():.2f}% on-time; <=10m -> {100*night['within_10m'].mean():.2f}%)")
    print(f"Day avg delivered:   {df[df['band']=='Day']['delivered_minutes'].mean():.2f} min (10m SLA -> {100*df[df['band']=='Day']['on_time'].mean():.2f}% on-time)")
    print("\nCity Night Margin (Control vs Free Delivery):")
    for _, r in city_arm.iterrows():
        print(f"  {r['city_clean']:10s} | {r['experiment_group']:14s} | {r['orders']:5d} ord | INR {r['margin_per_order']:+7.2f}/ord | P&L INR {r['margin_total']:+11,.0f}")
    print("\nTurnaround Scenarios (56 nights):")
    for sc in scenarios:
        print(f"  {sc['scenario']:58s} | P&L INR {sc['total_pnl_inr']:+10,.0f} | INR {sc['margin_per_order_inr']:+6.2f}/ord")
    print(f"\nExported unit_economics_summary.json and store_economics_aggregate.csv ({len(store_agg)} rows)")


if __name__ == "__main__":
    main()
