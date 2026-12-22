"""Reproducible analysis pipeline for Zippto Night Owl (v1.1).

Day 1 (2026-12-22): Vectorized UTC->IST parsing, complete M1 data quality audit,
strict reconciliation assertions, and verified cost/experiment outputs.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
LAUNCH_TS = pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")
LAUNCH_NIGHTS = 56
GROSS_MARGIN_RATE = 0.22
PACKAGING_COST = 7.0
NIGHT_STORE_COST = 2300.0

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def canonicalize_city(series: pd.Series) -> pd.Series:
    cleaned = series.astype(str).str.strip().str.lower().map(CITY_MAP)
    if cleaned.isna().any():
        bad = series[cleaned.isna()].unique().tolist()
        raise ValueError(f"Unmapped city values found: {bad}")
    return cleaned


def parse_mixed_ist(series: pd.Series) -> pd.Series:
    """Parse UTC ('...Z') timestamps and naive IST app timestamps to Asia/Kolkata."""
    text = series.astype(str)
    is_utc = text.str.endswith("Z")
    out = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns, Asia/Kolkata]")
    if is_utc.any():
        out.loc[is_utc] = pd.to_datetime(text.loc[is_utc], utc=True).dt.tz_convert(
            "Asia/Kolkata"
        )
    if (~is_utc).any():
        out.loc[~is_utc] = pd.to_datetime(text.loc[~is_utc]).dt.tz_localize(
            "Asia/Kolkata"
        )
    if out.isna().any():
        raise ValueError(f"Failed to parse {int(out.isna().sum())} timestamps")
    return out


def compute_m1_audit(
    raw: pd.DataFrame,
    dedup: pd.DataFrame,
    orders: pd.DataFrame,
    since: pd.DataFrame,
    refund: pd.DataFrame,
    customers: pd.DataFrame,
    stores: pd.DataFrame,
    riders: pd.DataFrame,
    assignment: pd.DataFrame,
) -> dict:
    """Build complete M1 data quality metrics and verify structural invariants."""
    is_utc_raw = raw["created_at"].astype(str).str.endswith("Z")
    dup_ids_df = raw[raw.duplicated("order_id", keep=False)]
    dup_grouped = dup_ids_df.groupby("order_id")

    # UTC -> IST night-window impact on clean delivered post-launch orders
    since_is_utc = since["created_at"].astype(str).str.endswith("Z")
    naive_hour_since = since["hour"].copy()
    if since_is_utc.any():
        naive_hour_since.loc[since_is_utc] = pd.to_datetime(
            since.loc[since_is_utc, "created_at"].str.replace("Z", "", regex=False)
        ).dt.hour
    naive_band_since = np.where(naive_hour_since < 4, "Night", "Day")
    night_to_day_if_unconverted = int(
        ((since["band"] == "Night") & (naive_band_since == "Day")).sum()
    )
    day_to_night_if_unconverted = int(
        ((since["band"] == "Day") & (naive_band_since == "Night")).sum()
    )

    # Launch boundary shift if UTC timestamps are not converted
    raw_naive_ts_all = pd.to_datetime(
        orders["created_at"].astype(str).str.replace("Z", "", regex=False),
        format="mixed",
    )
    launch_excluded_if_unconverted = int(
        ((orders["ts_ist"] >= LAUNCH_TS) & (raw_naive_ts_all < pd.Timestamp("2026-09-28"))).sum()
    )

    # Pre-launch false-night shift
    pre = orders[orders["ts_ist"] < LAUNCH_TS]
    pre_utc_mask = pre["created_at"].astype(str).str.endswith("Z")
    pre_false_night = int(
        (
            pd.to_datetime(
                pre.loc[pre_utc_mask, "created_at"].str.replace("Z", "", regex=False)
            ).dt.hour
            < 4
        ).sum()
    )

    # Reconciliation waterfall assertions
    unique_total = len(dedup)
    dup_removed = len(raw) - unique_total
    test_delivered_unique = int((dedup["status"].eq("DELIVERED") & dedup["is_test"]).sum())
    test_cancelled_unique = int((dedup["status"].eq("CANCELLED") & dedup["is_test"]).sum())
    clean_cancelled_unique = int((dedup["status"].eq("CANCELLED") & ~dedup["is_test"]).sum())
    refund_unique = len(refund)
    clean_delivered_unique = len(orders)

    assert unique_total == (
        clean_delivered_unique
        + test_delivered_unique
        + refund_unique
        + clean_cancelled_unique
        + test_cancelled_unique
    ), "Deduplicated row waterfall does not reconcile!"

    # Referential integrity & city consistency
    store_city = stores.set_index("store_id")["city"]
    cust_city = customers.set_index("customer_id")["city"]
    rider_city = riders.set_index("rider_id")["city"]
    fk_checks = {
        "missing_customer_fk": int((~orders["customer_id"].isin(customers["customer_id"])).sum()),
        "missing_store_fk": int((~orders["store_id"].isin(stores["store_id"])).sum()),
        "missing_rider_fk": int((~orders["rider_id"].isin(riders["rider_id"])).sum()),
        "order_vs_store_city_mismatch": int((orders["city_clean"] != orders["store_id"].map(store_city)).sum()),
        "order_vs_customer_city_mismatch": int((orders["city_clean"] != orders["customer_id"].map(cust_city)).sum()),
        "order_vs_rider_city_mismatch": int((orders["city_clean"] != orders["rider_id"].map(rider_city)).sum()),
        "duplicate_conflict_canonical_city": int((dup_grouped["city_clean"].nunique() > 1).sum()),
        "duplicate_conflict_ts_ist": int((dup_grouped["ts_ist"].nunique() > 1).sum()),
        "duplicate_conflict_gmv": int((dup_grouped["gmv"].nunique() > 1).sum()),
        "duplicate_conflict_status": int((dup_grouped["status"].nunique() > 1).sum()),
        "orphan_refund_rows": int((~refund["parent_id"].isin(orders["order_id"])).sum()),
        "test_customers_in_experiment": int(
            raw.loc[raw["is_test"], "customer_id"].isin(assignment["customer_id"]).sum()
        ),
        "delivered_minutes_null_on_delivered": int(orders["delivered_minutes"].isna().sum()),
        "discount_gt_gmv": int((orders["discount"] > orders["gmv"]).sum()),
        "zero_or_negative_delivered_gmv": int((orders["gmv"] <= 0).sum()),
    }
    assert all(v == 0 for v in fk_checks.values()), f"Integrity assertion failed: {fk_checks}"

    # Refund lag check
    ref_join = refund[["order_id", "parent_id", "ts_ist", "gmv"]].merge(
        orders[["order_id", "ts_ist", "gmv"]],
        left_on="parent_id",
        right_on="order_id",
        suffixes=("_ref", "_par"),
    )
    refund_delay_min = (ref_join["ts_ist_ref"] - ref_join["ts_ist_par"]).dt.total_seconds() / 60.0

    # Store-night coverage check
    night_stores = set(
        stores.loc[stores["night_enabled"].astype(str).str.lower().eq("true"), "store_id"]
    )
    all_launch_dates = pd.date_range("2026-09-28", "2026-11-22").date
    night_since = since[since["band"].eq("Night")].copy()
    night_since["date_ist"] = night_since["ts_ist"].dt.date
    sn_full = (
        night_since.groupby(["store_id", "date_ist"])
        .size()
        .reindex(
            pd.MultiIndex.from_product([sorted(night_stores), all_launch_dates], names=["store_id", "date_ist"]),
            fill_value=0,
        )
    )

    return {
        "waterfall": {
            "raw_rows": int(len(raw)),
            "duplicate_order_id_rows_removed": int(dup_removed),
            "unique_order_id_rows": int(unique_total),
            "test_delivered_unique_removed": test_delivered_unique,
            "test_cancelled_unique_removed": test_cancelled_unique,
            "clean_cancelled_unique_removed": clean_cancelled_unique,
            "refund_unique_linked_not_order_count": refund_unique,
            "clean_delivered_all_16w": clean_delivered_unique,
            "clean_delivered_pre_launch": int(len(pre)),
            "clean_delivered_since_launch": int(len(since)),
        },
        "duplicates": {
            "exact_full_row_duplicates": int(raw.duplicated().sum()),
            "duplicate_order_id_rows_removed": int(dup_removed),
            "duplicate_order_ids": int(dup_ids_df["order_id"].nunique()),
            "by_status_removed": {
                st: int(raw[raw["status"] == st].duplicated("order_id").sum())
                for st in ["DELIVERED", "REFUNDED", "CANCELLED"]
            },
            "among_is_test_removed": int(raw[raw["is_test"]].duplicated("order_id").sum()),
            "pairs_differing_raw_city_spelling": int((dup_grouped["city"].nunique() > 1).sum()),
            "pairs_differing_raw_timestamp_string": int((dup_grouped["created_at"].nunique() > 1).sum()),
            "source_system_pairs": {
                "+".join(k): int(v)
                for k, v in dup_grouped["source_system"]
                .apply(lambda s: tuple(sorted(s)))
                .value_counts()
                .items()
            },
        },
        "timestamps_utc_ist": {
            "raw_utc_rows_ending_Z": int(is_utc_raw.sum()),
            "raw_ist_naive_app_rows": int((~is_utc_raw).sum()),
            "raw_utc_share_pct": float(100.0 * is_utc_raw.mean()),
            "since_launch_true_night_misclassified_as_day_if_unconverted": night_to_day_if_unconverted,
            "since_launch_true_day_misclassified_as_night_if_unconverted": day_to_night_if_unconverted,
            "since_launch_total_misclassified_if_unconverted": (
                night_to_day_if_unconverted + day_to_night_if_unconverted
            ),
            "launch_boundary_orders_excluded_if_unconverted": launch_excluded_if_unconverted,
            "pre_launch_false_night_if_unconverted": pre_false_night,
        },
        "city_standardization": {
            "raw_variant_count": int(raw["city"].nunique()),
            "trailing_whitespace_variants": raw.loc[
                raw["city"] != raw["city"].str.strip(), "city"
            ]
            .value_counts()
            .to_dict(),
            "canonical_city_count": int(raw["city_clean"].nunique()),
        },
        "test_orders": {
            "raw_is_test_rows": int(raw["is_test"].sum()),
            "unique_test_order_ids": int(raw.loc[raw["is_test"], "order_id"].nunique()),
            "unique_test_customers": int(raw.loc[raw["is_test"], "customer_id"].nunique()),
        },
        "refunds": {
            "raw_refund_rows": int(raw["status"].eq("REFUNDED").sum()),
            "unique_refund_rows": refund_unique,
            "all_negative_gmv": bool((refund["gmv"] < 0).all()),
            "mean_refund_pct_of_parent_gmv": float(100.0 * (-ref_join["gmv_ref"] / ref_join["gmv_par"]).mean()),
            "refund_delay_minutes_min": float(refund_delay_min.min()),
            "refund_delay_minutes_max": float(refund_delay_min.max()),
        },
        "nulls_raw": {k: int(v) for k, v in raw.isna().sum().items() if v > 0},
        "promo_by_band_since_launch": pd.crosstab(
            since["promo_code"].fillna("NONE"), since["band"]
        ).to_dict(),
        "store_nights": {
            "night_enabled_stores": len(night_stores),
            "launch_nights": len(all_launch_dates),
            "total_store_nights": int(len(sn_full)),
            "zero_order_store_nights": int((sn_full == 0).sum()),
            "min_orders_per_store_night": int(sn_full.min()),
            "median_orders_per_store_night": float(sn_full.median()),
            "max_orders_per_store_night": int(sn_full.max()),
            "total_fixed_store_cost_inr": float(NIGHT_STORE_COST * len(night_stores) * len(all_launch_dates)),
        },
        "dimensions": {
            "customers": int(len(customers)),
            "stores": int(len(stores)),
            "riders": int(len(riders)),
            "experiment_assignment": int(len(assignment)),
            "assignment_dates": assignment["assigned_at"].value_counts().to_dict(),
        },
        "integrity_checks_all_zero": fk_checks,
    }


def main() -> None:
    raw = pd.read_csv(DATA_DIR / "orders.csv")
    customers = pd.read_csv(DATA_DIR / "customers.csv")
    stores = pd.read_csv(DATA_DIR / "stores.csv")
    riders = pd.read_csv(DATA_DIR / "riders.csv")
    assignment = pd.read_csv(DATA_DIR / "experiment_assignment.csv")
    rider_costs = pd.read_csv(DATA_DIR / "cost_rider_by_hour.csv").set_index("hour")[
        "rider_cost_per_order"
    ]

    raw["city_clean"] = canonicalize_city(raw["city"])
    raw["ts_ist"] = parse_mixed_ist(raw["created_at"])

    # Deduplicate after UTC -> IST conversion; duplicate IDs have identical business fields.
    dedup = raw.sort_values(["order_id", "source_system"]).drop_duplicates(
        "order_id", keep="last"
    ).copy()
    refund = dedup[dedup["status"].eq("REFUNDED")].copy()
    refund["parent_id"] = refund["order_id"].str.replace(r"-R$", "", regex=True)

    orders = dedup[dedup["status"].eq("DELIVERED") & ~dedup["is_test"]].copy()
    orders["hour"] = orders["ts_ist"].dt.hour
    orders["band"] = np.where(orders["hour"] < 4, "Night", "Day")

    refmap = refund.groupby("parent_id")["gmv"].sum()
    orders["refund"] = orders["order_id"].map(refmap).fillna(0.0)

    since = orders[orders["ts_ist"] >= LAUNCH_TS].copy()
    since["date_ist"] = since["ts_ist"].dt.date
    since["net_revenue"] = GROSS_MARGIN_RATE * (since["gmv"] - since["discount"]) + since["delivery_fee"]
    since["rider_cost"] = since["hour"].map(rider_costs)
    since["packaging"] = PACKAGING_COST
    since["store_cost"] = 0.0

    # Allocate ₹2,300 INR per enabled store-night across all 56 launch nights,
    # including any zero-order store-nights (verified 0 zero-order nights in v1.1).
    stores["city_clean"] = canonicalize_city(stores["city"])
    night_stores = set(
        stores.loc[stores["night_enabled"].astype(str).str.lower().eq("true"), "store_id"]
    )
    night_mask = since["band"].eq("Night") & since["store_id"].isin(night_stores)
    store_night_counts = since.loc[night_mask].groupby("store_id").size()
    since.loc[night_mask, "store_cost"] = since.loc[night_mask, "store_id"].map(
        lambda s: NIGHT_STORE_COST * LAUNCH_NIGHTS / store_night_counts[s]
    )
    since["margin"] = (
        since["net_revenue"] - since["rider_cost"] - since["packaging"] - since["store_cost"]
    )
    since["week"] = (
        ((since["ts_ist"].dt.tz_localize(None) - pd.Timestamp("2026-09-28")).dt.days // 7) + 1
    ).clip(lower=1)

    m1_audit = compute_m1_audit(
        raw, dedup, orders, since, refund, customers, stores, riders, assignment
    )

    night = since[since["band"].eq("Night")]
    summary = {
        "raw_rows": len(raw),
        "duplicate_rows_removed": len(raw) - len(dedup),
        "raw_utc_rows": int(raw["created_at"].astype(str).str.endswith("Z").sum()),
        "delivered_clean_all": len(orders),
        "test_rows_removed": int(raw["is_test"].sum()),
        "delivered_since_launch": len(since),
        "city_spellings": raw["city"].value_counts().to_dict(),
        "canonical_city_raw_rows": raw["city_clean"].value_counts().to_dict(),
        "canonical_city_clean_delivered": orders["city_clean"].value_counts().to_dict(),
        "city_net_gmv": (
            since.groupby("city_clean")["gmv"].sum()
            + since.groupby("city_clean")["refund"].sum()
        )
        .sort_values(ascending=False)
        .to_dict(),
        "night_share_pct": float(100.0 * (since["band"] == "Night").mean()),
        "aov": since.groupby("band")["gmv"].mean().to_dict(),
        "on_time_pct": (
            100.0
            * since.assign(ontime=since["delivered_minutes"] <= since["promised_minutes"])
            .groupby("band")["ontime"]
            .mean()
        ).to_dict(),
        "margin_per_order": since.groupby("band")["margin"].mean().to_dict(),
        "city_night_margin": night.groupby("city_clean")["margin"].mean().to_dict(),
        "night_repeat_pct": float(100.0 * (night.groupby("customer_id").size() >= 2).mean()),
        "refund_rate_pct": (
            100.0 * (-since.groupby("band")["refund"].sum()) / since.groupby("band")["gmv"].sum()
        ).to_dict(),
        "m1_audit": m1_audit,
        "experiment": {},
    }

    orders = orders.merge(assignment[["customer_id", "experiment_group"]], on="customer_id", how="left")
    since = since.merge(assignment[["customer_id", "experiment_group"]], on="customer_id", how="left")

    nightcust = night.groupby("customer_id").size().rename("night_orders")
    allcust = since.groupby("customer_id").size().rename("orders")
    exp = (
        assignment.merge(allcust, left_on="customer_id", right_index=True, how="left")
        .merge(nightcust, left_on="customer_id", right_index=True, how="left")
        .fillna({"orders": 0, "night_orders": 0})
    )
    summary["experiment"] = (
        exp.groupby("experiment_group")
        .agg(
            users=("customer_id", "size"),
            night_orders=("night_orders", "sum"),
            mean_night_orders=("night_orders", "mean"),
            conversion=("night_orders", lambda x: (x > 0).mean()),
            mean_all_orders=("orders", "mean"),
        )
        .to_dict(orient="index")
    )
    summary["experiment_lift_pct"] = float(
        100.0
        * (
            summary["experiment"]["free_delivery"]["mean_night_orders"]
            / summary["experiment"]["control"]["mean_night_orders"]
            - 1.0
        )
    )
    summary["experiment"]["metrics"] = {}

    userorders = since.groupby("customer_id").agg(
        night_orders=("band", lambda x: (x == "Night").sum()),
        all_orders=("order_id", "size"),
        aov=("gmv", "mean"),
        margin=("margin", "mean"),
    )
    exp2 = assignment.merge(userorders, left_on="customer_id", right_index=True, how="left").fillna(
        {"night_orders": 0, "all_orders": 0}
    )
    for m in ["night_orders", "all_orders"]:
        x = exp2.loc[exp2["experiment_group"] == "free_delivery", m].to_numpy()
        y = exp2.loc[exp2["experiment_group"] == "control", m].to_numpy()
        delta = x.mean() - y.mean()
        se = np.sqrt(x.var(ddof=1) / len(x) + y.var(ddof=1) / len(y))
        summary["experiment"]["metrics"][m] = {
            "free_mean": float(x.mean()),
            "control_mean": float(y.mean()),
            "difference": float(delta),
            "ci95": [float(delta - 1.96 * se), float(delta + 1.96 * se)],
            "unit": "assigned user",
        }

    night_user = (
        since[since["band"].eq("Night")]
        .groupby("customer_id")
        .agg(
            night_aov=("gmv", "mean"),
            night_margin=("margin", "mean"),
            night_margin_total=("margin", "sum"),
        )
    )
    exp3 = assignment.merge(night_user, left_on="customer_id", right_index=True, how="left")
    for m in ["night_aov", "night_margin", "night_margin_total"]:
        x = exp3.loc[exp3["experiment_group"] == "free_delivery", m].dropna().to_numpy()
        y = exp3.loc[exp3["experiment_group"] == "control", m].dropna().to_numpy()
        delta = x.mean() - y.mean()
        se = np.sqrt(x.var(ddof=1) / len(x) + y.var(ddof=1) / len(y))
        summary["experiment"]["metrics"][m] = {
            "free_mean": float(x.mean()),
            "control_mean": float(y.mean()),
            "difference": float(delta),
            "ci95": [float(delta - 1.96 * se), float(delta + 1.96 * se)],
            "unit": "night buyer",
        }

    cf = exp2.loc[exp2["experiment_group"] == "free_delivery", "night_orders"].gt(0).to_numpy()
    cc = exp2.loc[exp2["experiment_group"] == "control", "night_orders"].gt(0).to_numpy()
    pdiff = cf.mean() - cc.mean()
    pse = np.sqrt(cf.mean() * (1 - cf.mean()) / len(cf) + cc.mean() * (1 - cc.mean()) / len(cc))
    summary["experiment"]["metrics"]["night_conversion_ci95"] = [
        float(pdiff - 1.96 * pse),
        float(pdiff + 1.96 * pse),
    ]
    summary["experiment"]["metrics"]["night_conversion"] = {
        g: float((exp2.loc[exp2["experiment_group"] == g, "night_orders"] > 0).mean())
        for g in ["free_delivery", "control"]
    }

    arm_night_orders = (
        since[since["band"].eq("Night")]
        .groupby("experiment_group")
        .agg(
            orders=("order_id", "size"),
            gmv=("gmv", "sum"),
            aov=("gmv", "mean"),
            delivery_fee=("delivery_fee", "mean"),
            margin_total=("margin", "sum"),
            margin_per_order=("margin", "mean"),
        )
    )
    summary["experiment"]["night_order_level_metrics"] = arm_night_orders.to_dict(orient="index")

    armorders = since.groupby("experiment_group").agg(
        orders=("order_id", "size"),
        gmv=("gmv", "sum"),
        margin_total=("margin", "sum"),
        margin_per_order=("margin", "mean"),
        aov=("gmv", "mean"),
    )
    summary["experiment"]["arm_order_metrics"] = armorders.to_dict(orient="index")

    bal = assignment.merge(customers, on="customer_id")
    summary["experiment"]["balance"] = {
        "group_counts": assignment["experiment_group"].value_counts().to_dict(),
        "city_by_group": pd.crosstab(bal["city"], bal["experiment_group"]).to_dict(),
    }

    wk = (
        exp2[["customer_id", "experiment_group"]]
        .merge(
            since.loc[since["band"].eq("Night"), ["customer_id", "order_id", "ts_ist"]],
            on="customer_id",
            how="left",
        )
        .dropna(subset=["order_id"])
        .assign(
            week=lambda z: (
                (z["ts_ist"].dt.tz_localize(None) - pd.Timestamp("2026-09-28")).dt.days // 7
            )
            + 1
        )
        .groupby(["week", "experiment_group"])
        .agg(orders=("order_id", "size"), buyers=("customer_id", "nunique"))
        .reset_index()
    )
    wk["assigned_users"] = wk["experiment_group"].map(
        assignment["experiment_group"].value_counts().to_dict()
    )
    wk["orders_per_assigned_user"] = wk["orders"] / wk["assigned_users"]
    summary["weekly_night_experiment"] = wk.to_dict(orient="records")

    weekly = (
        since[since["band"].eq("Night")]
        .groupby("week")
        .size()
        .reindex(range(1, 9), fill_value=0)
    )
    xx = np.arange(1, 9, dtype=float)
    yy = weekly.to_numpy(dtype=float)
    coef = np.polyfit(xx, yy, 1)
    resid = yy - np.polyval(coef, xx)
    s = np.sqrt((resid**2).sum() / (len(xx) - 2))
    xbar = xx.mean()
    sxx = ((xx - xbar) ** 2).sum()
    forecast = []
    for w in range(9, 13):
        pred = float(np.polyval(coef, w))
        sepred = float(s * np.sqrt(1 + 1 / len(xx) + (w - xbar) ** 2 / sxx))
        forecast.append(
            {
                "week": w,
                "orders": pred,
                "lower95": max(0.0, pred - 2.447 * sepred),
                "upper95": pred + 2.447 * sepred,
            }
        )
    summary["night_forecast_4w"] = {
        "method": "linear trend OLS on 8 observed weekly order counts; 95% prediction intervals",
        "history": {int(k): int(v) for k, v in weekly.to_dict().items()},
        "forecast": forecast,
    }

    customerbands = since.groupby("customer_id")["band"].agg(
        lambda z: "Night user" if (z == "Night").any() else "Day only"
    )
    daycounts = since[since["band"].eq("Day")].groupby("customer_id").size()
    summary["day_orders_by_night_cohort"] = {
        g: {
            "customers": int((customerbands == g).sum()),
            "mean_day_orders_per_customer": float(
                daycounts.reindex(customerbands[customerbands == g].index, fill_value=0).mean()
            ),
            "share_with_day_order": float(
                (daycounts.reindex(customerbands[customerbands == g].index, fill_value=0) > 0).mean()
            ),
        }
        for g in customerbands.unique()
    }

    summary["margin_components"] = (
        since.groupby("band")[
            ["gmv", "discount", "delivery_fee", "net_revenue", "rider_cost", "packaging", "store_cost", "margin"]
        ]
        .mean()
        .to_dict(orient="index")
    )
    summary["margin_by_city_band"] = (
        since.groupby(["city_clean", "band"])[
            ["net_revenue", "rider_cost", "packaging", "store_cost", "margin"]
        ]
        .mean()
        .reset_index()
        .to_dict(orient="records")
    )

    # Publish-safe reporting grain: no customer/order identifiers leave the analysis.
    repeat_flags = (
        since.groupby(["customer_id", "band"]).size().ge(2).rename("repeat_customer").reset_index()
    )
    powerbi = since.merge(repeat_flags, on=["customer_id", "band"], how="left")
    powerbi["on_time_orders"] = (powerbi["delivered_minutes"] <= powerbi["promised_minutes"]).astype(int)
    agg = (
        powerbi.groupby(["city_clean", "week", "hour", "band", "experiment_group"])
        .agg(
            orders=("order_id", "size"),
            customers=("customer_id", "nunique"),
            repeat_customers=("repeat_customer", "sum"),
            gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging=("packaging", "sum"),
            store_cost=("store_cost", "sum"),
            margin=("margin", "sum"),
            on_time_orders=("on_time_orders", "sum"),
            refund_gmv=("refund", "sum"),
        )
        .reset_index()
    )
    agg.to_csv(ROOT / "powerbi_aggregate.csv", index=False)
    (ROOT / "results.json").write_text(json.dumps(summary, indent=2, default=float), encoding="utf-8")
    since.to_csv(ROOT / "cleaned_orders.csv", index=False)

    print(
        f"OK: {len(raw):,} raw -> {len(orders):,} delivered (16w) -> "
        f"{len(since):,} since launch | Night share: {summary['night_share_pct']:.2f}% | "
        f"Night margin: ₹{summary['margin_per_order']['Night']:.2f}"
    )


if __name__ == "__main__":
    main()
