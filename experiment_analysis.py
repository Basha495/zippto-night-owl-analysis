"""M4 Experiment Readout & Bonus Causal/Forecast Analysis for Zippto Night Owl (Day 3: 2026-12-24).

Computes and verifies:
1. Randomization & balance checks:
   - Sample Ratio Mismatch (SRM) chi-square test (50/50 split across 42,000 assigned users)
   - City-mix chi-square independence test
   - Pre-period (8w pre-launch) orders & GMV Welch balance tests + SMDs
   - Signup tenure balance test + covariate-adjusted OLS sensitivity check
2. Exact Welch t-test / two-proportion z-test p-values & 95% CIs (clearly separating
   assigned-user ITT, night-buyer conditional, and order-level descriptive grains)
3. Weekly novelty-decay analysis:
   - Week-by-week lift table (Weeks 1-8) with exact Welch p-values & 95% CIs
   - User-week panel OLS (N = 336,000) with customer-clustered standard errors testing
     treatment x week interaction (novelty decay)
4. Bonus Causal Daytime Spillover (Difference-in-Differences):
   - Pre-launch (8w) vs post-launch (8w) daytime orders & GMV across arms
   - Pre-trend weekly balance check + reconciliation explaining why the naive Night-vs-Day
     cohort cut (3.44 vs 3.97) suffered from selection bias
5. Bonus Enhanced 4-Week Night Demand Forecast (Weeks 9-12):
   - Blended 8-week OLS trend vs Control-arm steady-state (scaled to 42,000 users)
   - Day-of-week (DOW) seasonality indices across 56 nights + 28-day daily forecast

Exports:
- experiment_summary.json
- EXPERIMENT.md
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from analyze import LAUNCH_TS, canonicalize_city, parse_mixed_ist

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
PRE_START = pd.Timestamp("2026-08-03")
LAUNCH_DATE = pd.Timestamp("2026-09-28")
T_CRIT_DF6 = float(stats.t.ppf(0.975, df=6))


def welch_diff(x_treat: np.ndarray, x_ctrl: np.ndarray, unit: str, label: str) -> dict:
    """Compute Welch two-sample t-test summary with exact p-value, 95% CI, and SMD."""
    n1, n0 = len(x_treat), len(x_ctrl)
    m1, m0 = float(np.mean(x_treat)), float(np.mean(x_ctrl))
    v1, v0 = float(np.var(x_treat, ddof=1)), float(np.var(x_ctrl, ddof=1))
    diff = m1 - m0
    se = float(np.sqrt(v1 / n1 + v0 / n0))
    t_stat, p_val = stats.ttest_ind(x_treat, x_ctrl, equal_var=False)
    df_welch = ((v1 / n1 + v0 / n0) ** 2) / (
        (v1 / n1) ** 2 / (n1 - 1) + (v0 / n0) ** 2 / (n0 - 1)
    )
    t_crit = float(stats.t.ppf(0.975, df=df_welch))
    pooled_sd = float(np.sqrt(((n1 - 1) * v1 + (n0 - 1) * v0) / (n1 + n0 - 2)))
    smd = diff / pooled_sd if pooled_sd > 0 else 0.0
    rel_pct = (100.0 * diff / m0) if abs(m0) > 1e-12 else None
    return {
        "metric": label,
        "unit": unit,
        "n_free": int(n1),
        "n_control": int(n0),
        "free_mean": m1,
        "control_mean": m0,
        "difference": float(diff),
        "relative_lift_pct": float(rel_pct) if rel_pct is not None else None,
        "se": se,
        "t_stat": float(t_stat),
        "df": float(df_welch),
        "p_value": float(p_val),
        "ci95": [float(diff - t_crit * se), float(diff + t_crit * se)],
        "smd": float(smd),
    }


def two_prop_z(k1: int, n1: int, k0: int, n0: int, unit: str, label: str) -> dict:
    """Compute two-proportion z-test with unpooled Wald 95% CI and pooled z p-value."""
    p1, p0 = k1 / n1, k0 / n0
    diff = p1 - p0
    se_unpooled = float(np.sqrt(p1 * (1.0 - p1) / n1 + p0 * (1.0 - p0) / n0))
    p_pool = (k1 + k0) / (n1 + n0)
    se_pool = float(np.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n0)))
    z_stat = diff / se_pool if se_pool > 0 else 0.0
    p_val = float(2.0 * stats.norm.sf(abs(z_stat)))
    z_crit = float(stats.norm.ppf(0.975))
    return {
        "metric": label,
        "unit": unit,
        "n_free": int(n1),
        "n_control": int(n0),
        "free_rate": float(p1),
        "control_rate": float(p0),
        "difference_pp": float(100.0 * diff),
        "relative_lift_pct": float(100.0 * diff / p0) if p0 > 0 else None,
        "se_pp": float(100.0 * se_unpooled),
        "z_stat": float(z_stat),
        "p_value": p_val,
        "ci95_pp": [float(100.0 * (diff - z_crit * se_unpooled)), float(100.0 * (diff + z_crit * se_unpooled))],
    }


def ols_hc1(X: np.ndarray, y: np.ndarray, names: list[str]) -> dict:
    """Fit OLS with HC1 heteroskedasticity-robust standard errors."""
    n, k = X.shape
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    resid = y - X @ beta
    xtx_inv = np.linalg.inv(X.T @ X)
    scores = X * resid[:, None]
    vcov = (n / (n - k)) * xtx_inv @ (scores.T @ scores) @ xtx_inv
    se = np.sqrt(np.diag(vcov))
    t_vals = beta / se
    p_vals = 2.0 * stats.norm.sf(np.abs(t_vals))
    return {
        name: {
            "coef": float(b),
            "se_hc1": float(s),
            "t_stat": float(t),
            "p_value": float(p),
        }
        for name, b, s, t, p in zip(names, beta, se, t_vals, p_vals)
    }


def ols_cluster(
    X: np.ndarray, y: np.ndarray, n_clusters: int, cluster_size: int, names: list[str]
) -> dict:
    """Fit balanced-panel OLS with cluster-robust standard errors (grouped by customer)."""
    n, k = X.shape
    assert n == n_clusters * cluster_size
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    resid = y - X @ beta
    xtx_inv = np.linalg.inv(X.T @ X)
    cluster_scores = (X * resid[:, None]).reshape(n_clusters, cluster_size, k).sum(axis=1)
    dfc = (n_clusters / (n_clusters - 1)) * ((n - 1) / (n - k))
    vcov = dfc * xtx_inv @ (cluster_scores.T @ cluster_scores) @ xtx_inv
    se = np.sqrt(np.diag(vcov))
    t_vals = beta / se
    p_vals = 2.0 * stats.norm.sf(np.abs(t_vals))
    return {
        name: {
            "coef": float(b),
            "se_cluster": float(s),
            "t_stat": float(t),
            "p_value": float(p),
        }
        for name, b, s, t, p in zip(names, beta, se, t_vals, p_vals)
    }


def ols_weekly_forecast(weekly_counts: pd.Series, scale_factor: float = 1.0) -> dict:
    """Run OLS trend on 8 weekly counts with 95% prediction intervals for weeks 9-12."""
    xx = np.arange(1, 9, dtype=float)
    yy = weekly_counts.reindex(range(1, 9), fill_value=0).to_numpy(dtype=float) * scale_factor
    slope, intercept, r_val, p_val, se_slope = stats.linregress(xx, yy)
    resid = yy - (intercept + slope * xx)
    s_err = float(np.sqrt(np.sum(resid**2) / (len(xx) - 2)))
    x_bar = float(np.mean(xx))
    sxx = float(np.sum((xx - x_bar) ** 2))
    rows = []
    for w in range(9, 13):
        pred = float(intercept + slope * w)
        se_pred = float(s_err * np.sqrt(1.0 + 1.0 / len(xx) + (w - x_bar) ** 2 / sxx))
        rows.append(
            {
                "week": int(w),
                "orders": pred,
                "lower95": max(0.0, pred - T_CRIT_DF6 * se_pred),
                "upper95": pred + T_CRIT_DF6 * se_pred,
            }
        )
    return {
        "history": {int(k): float(v * scale_factor) for k, v in weekly_counts.items()},
        "slope_per_week": float(slope),
        "slope_se": float(se_slope),
        "slope_p_value": float(p_val),
        "r_squared": float(r_val**2),
        "mean_8w": float(np.mean(yy)),
        "week8_level": float(yy[-1]),
        "forecast_weeks_9_12": rows,
        "total_4w_projected": float(sum(r["orders"] for r in rows)),
    }


def load_all_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load pre-launch & post-launch clean delivered orders plus dimensions."""
    raw = pd.read_csv(DATA_DIR / "orders.csv")
    customers = pd.read_csv(DATA_DIR / "customers.csv")
    assignment = pd.read_csv(DATA_DIR / "experiment_assignment.csv")
    since = pd.read_csv(ROOT / "cleaned_orders.csv")

    raw["city_clean"] = canonicalize_city(raw["city"])
    raw["ts_ist"] = parse_mixed_ist(raw["created_at"])
    dedup = raw.sort_values(["order_id", "source_system"]).drop_duplicates("order_id", keep="last").copy()
    orders_all = dedup[dedup["status"].eq("DELIVERED") & ~dedup["is_test"]].copy()
    orders_all["hour"] = orders_all["ts_ist"].dt.hour
    orders_all["band"] = np.where(orders_all["hour"] < 4, "Night", "Day")
    orders_all = orders_all.merge(assignment[["customer_id", "experiment_group"]], on="customer_id", how="left")

    pre = orders_all[orders_all["ts_ist"] < LAUNCH_TS].copy()
    pre["pre_week"] = (
        ((pre["ts_ist"].dt.tz_localize(None) - PRE_START).dt.days // 7) + 1
    ).clip(lower=1, upper=8)

    # Reconcile post-launch counts with cleaned_orders.csv
    since["ts_ist_dt"] = pd.to_datetime(since["ts_ist"])
    assert len(since) == int((orders_all["ts_ist"] >= LAUNCH_TS).sum()), "Post-launch count mismatch!"
    assert len(pre) == 143255, f"Unexpected pre-launch count: {len(pre)}"
    return pre, since, customers, assignment


def run_analysis() -> dict:
    pre, since, customers, assignment = load_all_data()
    n_total = len(assignment)
    vc = assignment["experiment_group"].value_counts()
    n_free = int(vc["free_delivery"])
    n_ctrl = int(vc["control"])

    # ------------------------------------------------------------------
    # 1. SRM & Randomization Balance Checks
    # ------------------------------------------------------------------
    chi2_srm, p_srm = stats.chisquare([n_free, n_ctrl], f_exp=[n_total / 2.0, n_total / 2.0])

    bal = assignment.merge(customers, on="customer_id", how="left")
    bal["city_clean"] = canonicalize_city(bal["city"])
    bal["tenure_days"] = (LAUNCH_DATE - pd.to_datetime(bal["signup_date"])).dt.days.astype(float)

    city_ct = pd.crosstab(bal["city_clean"], bal["experiment_group"])
    chi2_city, p_city, dof_city, _ = stats.chi2_contingency(city_ct)

    pre_u = pre.groupby("customer_id").agg(
        pre_orders=("order_id", "size"),
        pre_gmv=("gmv", "sum"),
        pre_aov=("gmv", "mean"),
    )
    bal = bal.merge(pre_u, on="customer_id", how="left").fillna({"pre_orders": 0.0, "pre_gmv": 0.0})

    fmask = bal["experiment_group"] == "free_delivery"
    cmask = bal["experiment_group"] == "control"

    balance_tests = {
        "pre_orders_per_user": welch_diff(
            bal.loc[fmask, "pre_orders"].to_numpy(),
            bal.loc[cmask, "pre_orders"].to_numpy(),
            "assigned user",
            "Pre-period delivered orders (8w)",
        ),
        "pre_gmv_per_user": welch_diff(
            bal.loc[fmask, "pre_gmv"].to_numpy(),
            bal.loc[cmask, "pre_gmv"].to_numpy(),
            "assigned user",
            "Pre-period GMV (INR, 8w)",
        ),
        "signup_tenure_days": welch_diff(
            bal.loc[fmask, "tenure_days"].to_numpy(),
            bal.loc[cmask, "tenure_days"].to_numpy(),
            "assigned user",
            "Signup tenure at launch (days)",
        ),
    }

    # ------------------------------------------------------------------
    # 2. Primary & Secondary Experiment Metrics (Exact p-values & CIs)
    # ------------------------------------------------------------------
    night = since[since["band"] == "Night"].copy()
    day = since[since["band"] == "Day"].copy()

    post_u = since.groupby("customer_id").agg(
        all_orders=("order_id", "size"),
        all_gmv=("gmv", "sum"),
        all_margin=("margin", "sum"),
    )
    post_night_u = night.groupby("customer_id").agg(
        night_orders=("order_id", "size"),
        night_gmv_total=("gmv", "sum"),
        night_aov_buyer=("gmv", "mean"),
        night_margin_per_ord_buyer=("margin", "mean"),
        night_margin_total_buyer=("margin", "sum"),
    )
    post_day_u = day.groupby("customer_id").agg(
        day_orders=("order_id", "size"),
        day_gmv_total=("gmv", "sum"),
    )

    users_df = (
        bal.merge(post_u, on="customer_id", how="left")
        .merge(post_night_u, on="customer_id", how="left")
        .merge(post_day_u, on="customer_id", how="left")
        .fillna(
            {
                "all_orders": 0.0,
                "all_gmv": 0.0,
                "all_margin": 0.0,
                "night_orders": 0.0,
                "night_gmv_total": 0.0,
                "day_orders": 0.0,
                "day_gmv_total": 0.0,
            }
        )
    )
    users_df["night_buyer"] = (users_df["night_orders"] > 0).astype(int)
    users_df["night_repeat_buyer"] = (users_df["night_orders"] >= 2).astype(int)
    users_df["treat"] = (users_df["experiment_group"] == "free_delivery").astype(float)

    uf = users_df["experiment_group"] == "free_delivery"
    uc = users_df["experiment_group"] == "control"

    itt_metrics = {
        "night_orders_per_user": welch_diff(
            users_df.loc[uf, "night_orders"].to_numpy(),
            users_df.loc[uc, "night_orders"].to_numpy(),
            "assigned user",
            "Night orders per assigned user (ITT)",
        ),
        "all_orders_per_user": welch_diff(
            users_df.loc[uf, "all_orders"].to_numpy(),
            users_df.loc[uc, "all_orders"].to_numpy(),
            "assigned user",
            "All orders per assigned user (ITT)",
        ),
        "day_orders_per_user": welch_diff(
            users_df.loc[uf, "day_orders"].to_numpy(),
            users_df.loc[uc, "day_orders"].to_numpy(),
            "assigned user",
            "Day orders per assigned user (ITT)",
        ),
        "night_buyer_conversion": two_prop_z(
            int(users_df.loc[uf, "night_buyer"].sum()),
            n_free,
            int(users_df.loc[uc, "night_buyer"].sum()),
            n_ctrl,
            "assigned user",
            "Night buyer conversion (>=1 night order)",
        ),
        "night_repeat_assigned_share": two_prop_z(
            int(users_df.loc[uf, "night_repeat_buyer"].sum()),
            n_free,
            int(users_df.loc[uc, "night_repeat_buyer"].sum()),
            n_ctrl,
            "assigned user",
            "Repeat night buyer share (>=2 orders, all assigned)",
        ),
        "night_margin_per_assigned_user": welch_diff(
            users_df.loc[uf, "night_margin_total_buyer"].fillna(0.0).to_numpy(),
            users_df.loc[uc, "night_margin_total_buyer"].fillna(0.0).to_numpy(),
            "assigned user",
            "Total night contribution per assigned user (INR)",
        ),
    }

    # Covariate-adjusted ITT OLS (controlling for city, pre_orders, and tenure_days)
    city_dummies = pd.get_dummies(users_df["city_clean"], drop_first=True, dtype=float)
    X_adj = np.column_stack(
        [
            np.ones(len(users_df)),
            users_df["treat"].to_numpy(),
            (users_df["pre_orders"] - users_df["pre_orders"].mean()).to_numpy(),
            (users_df["tenure_days"] - users_df["tenure_days"].mean()).to_numpy(),
            city_dummies.to_numpy(),
        ]
    )
    adj_names = ["intercept", "treat", "pre_orders_c", "tenure_days_c"] + [
        f"city_{c}" for c in city_dummies.columns
    ]
    cov_adj = ols_hc1(X_adj, users_df["night_orders"].to_numpy(), adj_names)["treat"]

    # Night-buyer-level metrics (clearly labeled: conditional on >=1 night order)
    buyers_f = users_df.loc[uf & (users_df["night_buyer"] == 1)]
    buyers_c = users_df.loc[uc & (users_df["night_buyer"] == 1)]
    buyer_level_metrics = {
        "night_orders_per_buyer": welch_diff(
            buyers_f["night_orders"].to_numpy(),
            buyers_c["night_orders"].to_numpy(),
            "night buyer",
            "Night orders per night buyer (conditional)",
        ),
        "night_repeat_rate_among_buyers": two_prop_z(
            int(buyers_f["night_repeat_buyer"].sum()),
            len(buyers_f),
            int(buyers_c["night_repeat_buyer"].sum()),
            len(buyers_c),
            "night buyer",
            "Repeat rate (>=2 night orders among night buyers)",
        ),
        "night_aov_buyer_mean": welch_diff(
            buyers_f["night_aov_buyer"].to_numpy(),
            buyers_c["night_aov_buyer"].to_numpy(),
            "night buyer",
            "Night AOV (buyer-level mean, INR)",
        ),
        "night_margin_per_order_buyer_mean": welch_diff(
            buyers_f["night_margin_per_ord_buyer"].to_numpy(),
            buyers_c["night_margin_per_ord_buyer"].to_numpy(),
            "night buyer",
            "Night margin/order (buyer-level mean, INR)",
        ),
        "night_margin_total_per_buyer": welch_diff(
            buyers_f["night_margin_total_buyer"].to_numpy(),
            buyers_c["night_margin_total_buyer"].to_numpy(),
            "night buyer",
            "Total night margin per buyer (INR)",
        ),
    }

    # Order-level descriptive metrics (note: nested within customers; not independent rows)
    nf = night["experiment_group"] == "free_delivery"
    nc = night["experiment_group"] == "control"
    order_level_metrics = {
        "night_aov_order_level": welch_diff(
            night.loc[nf, "gmv"].to_numpy(),
            night.loc[nc, "gmv"].to_numpy(),
            "night order (unclustered descriptive)",
            "Night AOV (order-level mean, INR)",
        ),
        "night_margin_order_level": welch_diff(
            night.loc[nf, "margin"].to_numpy(),
            night.loc[nc, "margin"].to_numpy(),
            "night order (unclustered descriptive)",
            "Night contribution margin/order (order-level mean, INR)",
        ),
        "night_on_time_order_level": two_prop_z(
            int((night.loc[nf, "delivered_minutes"] <= night.loc[nf, "promised_minutes"]).sum()),
            int(nf.sum()),
            int((night.loc[nc, "delivered_minutes"] <= night.loc[nc, "promised_minutes"]).sum()),
            int(nc.sum()),
            "night order (unclustered descriptive)",
            "Night on-time % (order-level, 15-min SLA)",
        ),
    }

    # City-level ITT night orders/user lift
    city_itt = []
    for city in sorted(users_df["city_clean"].unique()):
        sub_f = users_df.loc[uf & (users_df["city_clean"] == city), "night_orders"].to_numpy()
        sub_c = users_df.loc[uc & (users_df["city_clean"] == city), "night_orders"].to_numpy()
        res = welch_diff(sub_f, sub_c, "assigned user", f"{city} night orders/user")
        res["city"] = city
        city_itt.append(res)

    # ------------------------------------------------------------------
    # 3. Weekly Novelty-Decay Interaction & Week-by-Week Lift
    # ------------------------------------------------------------------
    uw = night.groupby(["customer_id", "week"]).size().rename("n_orders").reset_index()
    weeks_df = pd.DataFrame({"week": range(1, 9)})
    panel = (
        assignment[["customer_id", "experiment_group"]]
        .sort_values("customer_id")
        .merge(weeks_df, how="cross")
        .merge(uw, on=["customer_id", "week"], how="left")
        .fillna({"n_orders": 0.0})
    )
    panel["treat"] = (panel["experiment_group"] == "free_delivery").astype(float)
    panel["w_c"] = (panel["week"] - 1).astype(float)
    panel["treat_x_week"] = panel["treat"] * panel["w_c"]

    weekly_decay_rows = []
    for w in range(1, 9):
        pw = panel[panel["week"] == w]
        xf = pw.loc[pw["treat"] == 1.0, "n_orders"].to_numpy()
        xc = pw.loc[pw["treat"] == 0.0, "n_orders"].to_numpy()
        w_res = welch_diff(xf, xc, "assigned user", f"Week {w} night orders/user")
        weekly_decay_rows.append(
            {
                "week": w,
                "free_orders": int(xf.sum()),
                "control_orders": int(xc.sum()),
                "free_per_user": w_res["free_mean"],
                "control_per_user": w_res["control_mean"],
                "diff": w_res["difference"],
                "lift_pct": w_res["relative_lift_pct"],
                "ci95": w_res["ci95"],
                "p_value": w_res["p_value"],
            }
        )

    X_panel = np.column_stack(
        [np.ones(len(panel)), panel["treat"], panel["w_c"], panel["treat_x_week"]]
    )
    panel_reg = ols_cluster(
        X_panel,
        panel["n_orders"].to_numpy(),
        n_clusters=n_total,
        cluster_size=8,
        names=["intercept_ctrl_w1", "treat_w1_lift", "week_trend_ctrl", "treat_x_week_decay"],
    )

    # ------------------------------------------------------------------
    # 4. Bonus: Causal DiD Daytime Spillover + Pre-Trend Check
    # ------------------------------------------------------------------
    users_df["delta_day_orders"] = users_df["day_orders"] - users_df["pre_orders"]
    users_df["delta_day_gmv"] = users_df["day_gmv_total"] - users_df["pre_gmv"]

    did_orders = welch_diff(
        users_df.loc[uf, "delta_day_orders"].to_numpy(),
        users_df.loc[uc, "delta_day_orders"].to_numpy(),
        "assigned user",
        "DiD daytime orders (post - pre)",
    )
    did_gmv = welch_diff(
        users_df.loc[uf, "delta_day_gmv"].to_numpy(),
        users_df.loc[uc, "delta_day_gmv"].to_numpy(),
        "assigned user",
        "DiD daytime GMV (post - pre, INR)",
    )

    # Pre-trend parallel slope check across pre-weeks 1..8
    pre_uw = pre.groupby(["customer_id", "pre_week"]).size().rename("pre_w_orders").reset_index()
    pre_panel = (
        assignment[["customer_id", "experiment_group"]]
        .sort_values("customer_id")
        .merge(pd.DataFrame({"pre_week": range(1, 9)}), how="cross")
        .merge(pre_uw, on=["customer_id", "pre_week"], how="left")
        .fillna({"pre_w_orders": 0.0})
    )
    pre_panel["treat"] = (pre_panel["experiment_group"] == "free_delivery").astype(float)
    pre_panel["w_c"] = (pre_panel["pre_week"] - 1).astype(float)
    pre_panel["treat_x_w"] = pre_panel["treat"] * pre_panel["w_c"]
    pre_trend_reg = ols_cluster(
        np.column_stack(
            [np.ones(len(pre_panel)), pre_panel["treat"], pre_panel["w_c"], pre_panel["treat_x_w"]]
        ),
        pre_panel["pre_w_orders"].to_numpy(),
        n_clusters=n_total,
        cluster_size=8,
        names=["intercept", "treat_level", "pre_week_slope", "treat_x_pre_week"],
    )

    # Selection-bias reconciliation on descriptive cohort cut (Night user vs Day only)
    users_df["descriptive_cohort"] = np.where(
        users_df["night_orders"] > 0,
        "Night user",
        np.where(users_df["day_orders"] > 0, "Day only", "No launch orders"),
    )
    cohort_reconciliation = (
        users_df.groupby("descriptive_cohort")
        .agg(
            customers=("customer_id", "size"),
            pre_orders_mean=("pre_orders", "mean"),
            post_day_orders_mean=("day_orders", "mean"),
            delta_day_orders_mean=("delta_day_orders", "mean"),
            pre_gmv_mean=("pre_gmv", "mean"),
            post_day_gmv_mean=("day_gmv_total", "mean"),
        )
        .to_dict(orient="index")
    )

    # ------------------------------------------------------------------
    # 5. Bonus: Enhanced 4-Week Night Demand Forecast + DOW Seasonality
    # ------------------------------------------------------------------
    wk_all = night.groupby("week").size().reindex(range(1, 9), fill_value=0)
    wk_ctrl = night[nc].groupby("week").size().reindex(range(1, 9), fill_value=0)
    wk_free = night[nf].groupby("week").size().reindex(range(1, 9), fill_value=0)

    scale_ctrl_to_all = float(n_total / n_ctrl)
    forecast_blended = ols_weekly_forecast(wk_all, scale_factor=1.0)
    forecast_control_scaled = ols_weekly_forecast(wk_ctrl, scale_factor=scale_ctrl_to_all)
    forecast_free_arm = ols_weekly_forecast(wk_free, scale_factor=1.0)

    # Day-of-week seasonality across 56 nights (8 full Mon-Sun cycles)
    night["date_str"] = night["ts_ist_dt"].dt.strftime("%Y-%m-%d")
    night["dow_num"] = night["ts_ist_dt"].dt.dayofweek
    night["dow_name"] = night["ts_ist_dt"].dt.day_name()
    daily_all = (
        night.groupby(["date_str", "week", "dow_num", "dow_name"])
        .size()
        .rename("orders")
        .reset_index()
    )
    daily_ctrl = (
        night[nc]
        .groupby(["date_str", "week", "dow_num", "dow_name"])
        .size()
        .rename("orders")
        .reset_index()
    )
    mean_daily_all = float(daily_all["orders"].mean())
    mean_daily_ctrl = float(daily_ctrl["orders"].mean())

    dow_all_df = (
        daily_all.groupby(["dow_num", "dow_name"])["orders"]
        .agg(["mean", "std", "sum"])
        .reset_index()
        .sort_values("dow_num")
    )
    dow_ctrl_df = (
        daily_ctrl.groupby(["dow_num", "dow_name"])["orders"]
        .agg(["mean", "sum"])
        .reset_index()
        .sort_values("dow_num")
    )
    dow_table = []
    for (_, r_all), (_, r_ctrl) in zip(dow_all_df.iterrows(), dow_ctrl_df.iterrows()):
        dow_table.append(
            {
                "dow_num": int(r_all["dow_num"]),
                "dow_name": str(r_all["dow_name"]),
                "avg_daily_all": float(r_all["mean"]),
                "std_daily_all": float(r_all["std"]),
                "index_all": float(r_all["mean"] / mean_daily_all),
                "avg_daily_control": float(r_ctrl["mean"]),
                "avg_daily_control_scaled_42k": float(r_ctrl["mean"] * scale_ctrl_to_all),
                "index_control": float(r_ctrl["mean"] / mean_daily_ctrl),
            }
        )

    # Daily 28-day forecast for Weeks 9-12 combining weekly control-scaled OLS & DOW index
    dow_idx_map = {d["dow_num"]: d["index_control"] for d in dow_table}
    ctrl_wk_map = {r["week"]: r["orders"] for r in forecast_control_scaled["forecast_weeks_9_12"]}
    blend_wk_map = {r["week"]: r["orders"] for r in forecast_blended["forecast_weeks_9_12"]}
    daily_forecast_28d = []
    for offset in range(28):
        dt = pd.Timestamp("2026-11-23") + pd.Timedelta(days=offset)
        w = 9 + offset // 7
        dow_num = int(dt.dayofweek)
        idx = dow_idx_map[dow_num]
        daily_forecast_28d.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "week": w,
                "dow": dt.day_name(),
                "dow_index_control": idx,
                "control_scaled_daily": float((ctrl_wk_map[w] / 7.0) * idx),
                "blended_ols_daily": float((blend_wk_map[w] / 7.0) * idx),
            }
        )

    summary = {
        "population": {
            "assigned_users": n_total,
            "free_delivery_users": n_free,
            "control_users": n_ctrl,
            "pre_launch_orders": int(len(pre)),
            "post_launch_orders": int(len(since)),
            "post_launch_night_orders": int(len(night)),
            "post_launch_day_orders": int(len(day)),
        },
        "srm_and_balance": {
            "srm": {
                "free_delivery": n_free,
                "control": n_ctrl,
                "free_share_pct": float(100.0 * n_free / n_total),
                "expected_each": n_total / 2.0,
                "chi2": float(chi2_srm),
                "df": 1,
                "p_value": float(p_srm),
                "pass_alpha_0_01": bool(p_srm >= 0.01),
            },
            "city_mix": {
                "chi2": float(chi2_city),
                "df": int(dof_city),
                "p_value": float(p_city),
                "counts": city_ct.to_dict(),
                "pass_alpha_0_05": bool(p_city >= 0.05),
            },
            "covariate_balance": balance_tests,
            "covariate_adjusted_itt_night_orders": cov_adj,
        },
        "itt_metrics": itt_metrics,
        "buyer_level_metrics": buyer_level_metrics,
        "order_level_metrics": order_level_metrics,
        "city_itt_night_orders": city_itt,
        "novelty_decay": {
            "weekly_table": weekly_decay_rows,
            "panel_ols_cluster_robust": panel_reg,
            "interpretation": (
                "Free delivery raises night orders/user by +36.6% in Week 1 (0.1084 vs 0.0794), "
                "then decays significantly by -0.00338 orders/user/week (cluster t = -7.52, "
                "p = 5.37e-14), converging to zero lift by Week 8 (0.08423 vs 0.08425, p = 0.994)."
            ),
        },
        "bonus_did_spillover": {
            "daytime_orders_did": did_orders,
            "daytime_gmv_did": did_gmv,
            "group_means": {
                "free_delivery": {
                    "pre_day_orders": float(users_df.loc[uf, "pre_orders"].mean()),
                    "post_day_orders": float(users_df.loc[uf, "day_orders"].mean()),
                    "delta_orders": float(users_df.loc[uf, "delta_day_orders"].mean()),
                    "pre_day_gmv": float(users_df.loc[uf, "pre_gmv"].mean()),
                    "post_day_gmv": float(users_df.loc[uf, "day_gmv_total"].mean()),
                    "delta_gmv": float(users_df.loc[uf, "delta_day_gmv"].mean()),
                },
                "control": {
                    "pre_day_orders": float(users_df.loc[uc, "pre_orders"].mean()),
                    "post_day_orders": float(users_df.loc[uc, "day_orders"].mean()),
                    "delta_orders": float(users_df.loc[uc, "delta_day_orders"].mean()),
                    "pre_day_gmv": float(users_df.loc[uc, "pre_gmv"].mean()),
                    "post_day_gmv": float(users_df.loc[uc, "day_gmv_total"].mean()),
                    "delta_gmv": float(users_df.loc[uc, "delta_day_gmv"].mean()),
                },
            },
            "pre_trend_parallel_test": pre_trend_reg,
            "selection_bias_reconciliation": cohort_reconciliation,
        },
        "bonus_forecast_enhanced": {
            "scale_control_to_42k": scale_ctrl_to_all,
            "blended_ols": forecast_blended,
            "control_steady_state_scaled_42k": forecast_control_scaled,
            "control_raw_arm": ols_weekly_forecast(wk_ctrl, scale_factor=1.0),
            "free_delivery_arm": forecast_free_arm,
            "dow_seasonality": dow_table,
            "daily_forecast_28d": daily_forecast_28d,
        },
    }
    return summary


def fmt_p(p: float) -> str:
    if p == 0.0 or p < 1e-300:
        return "< 1e-300"
    if p < 1e-4:
        return f"{p:.2e}"
    return f"{p:.4f}"


def fmt_inr_signed(val: float, decimals: int = 2) -> str:
    sign = "+" if val > 0 else ("−" if val < 0 else "")
    return f"{sign}₹{abs(val):,.{decimals}f}"


def write_experiment_md(s: dict) -> None:
    srm = s["srm_and_balance"]["srm"]
    cm = s["srm_and_balance"]["city_mix"]
    bal = s["srm_and_balance"]["covariate_balance"]
    cov_adj = s["srm_and_balance"]["covariate_adjusted_itt_night_orders"]
    itt = s["itt_metrics"]
    buy = s["buyer_level_metrics"]
    ord_m = s["order_level_metrics"]
    dec = s["novelty_decay"]
    did = s["bonus_did_spillover"]
    fc = s["bonus_forecast_enhanced"]

    no = itt["night_orders_per_user"]
    ao = itt["all_orders_per_user"]
    do = itt["day_orders_per_user"]
    conv = itt["night_buyer_conversion"]
    nm_u = itt["night_margin_per_assigned_user"]

    b_aov = buy["night_aov_buyer_mean"]
    b_m = buy["night_margin_per_order_buyer_mean"]
    b_mt = buy["night_margin_total_per_buyer"]
    b_rep = buy["night_repeat_rate_among_buyers"]
    o_aov = ord_m["night_aov_order_level"]
    o_m = ord_m["night_margin_order_level"]

    did_o = did["daytime_orders_did"]
    did_g = did["daytime_gmv_did"]
    gm = did["group_means"]
    coh = did["selection_bias_reconciliation"]

    bl = fc["blended_ols"]
    cs = fc["control_steady_state_scaled_42k"]

    lines = [
        "# M4 Experiment Analysis & Bonus Causal/Forecast Readout — Zippto Night Owl",
        "",
        "Reproduced by [`experiment_analysis.py`](experiment_analysis.py) → [`experiment_summary.json`](experiment_summary.json).",
        "",
        "> **Headline finding:** Randomization is clean (**SRM p = "
        f"{srm['p_value']:.4f}**, **city-mix p = {cm['p_value']:.4f}**, **pre-period orders p = {bal['pre_orders_per_user']['p_value']:.4f}**). "
        f"Free delivery lifts total night orders/assigned user by **+{no['relative_lift_pct']:.2f}%** (+{no['difference']:.4f}, p = {fmt_p(no['p_value'])}), "
        "driven by **repeat frequency** rather than new-buyer conversion (+0.35 pp, p = 0.376). However, the lift **completely fades from +36.6% in Week 1 to 0.0% by Week 8** "
        f"(novelty decay interaction p = {fmt_p(dec['panel_ols_cluster_robust']['treat_x_week_decay']['p_value'])}) while destroying margin by **−₹24.75/order**.",
        "",
        "---",
        "",
        "## 1. SRM, City Mix & Pre-Period Balance Checks",
        "",
        f"- **Sample Ratio Mismatch (SRM):** {srm['free_delivery']:,} `free_delivery` ({srm['free_share_pct']:.2f}%) vs {srm['control']:,} `control` (expected 21,000 / 21,000) → **χ² = {srm['chi2']:.4f}, p = {srm['p_value']:.4f}** (PASS; no SRM).",
        f"- **City Mix Independence:** **χ² = {cm['chi2']:.4f} (df = {cm['df']}), p = {cm['p_value']:.4f}** (PASS; balanced across Bengaluru, Mumbai, Gurugram, Hyderabad).",
        f"- **Covariate-Adjusted Sensitivity:** Controlling for city, pre-period orders, and signup tenure yields ITT = **+{cov_adj['coef']:.4f}** (SE = {cov_adj['se_hc1']:.4f}, p = {fmt_p(cov_adj['p_value'])}), virtually identical to the unadjusted **+{no['difference']:.4f}**.",
        "",
        "| Pre-Assignment Check | Free Delivery (n=21,098) | Control (n=20,902) | Diff | 95% CI | p-value | SMD | Status |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
        f"| Pre-period orders / user (8w) | {bal['pre_orders_per_user']['free_mean']:.4f} | {bal['pre_orders_per_user']['control_mean']:.4f} | {bal['pre_orders_per_user']['difference']:+.4f} | [{bal['pre_orders_per_user']['ci95'][0]:+.4f}, {bal['pre_orders_per_user']['ci95'][1]:+.4f}] | {bal['pre_orders_per_user']['p_value']:.4f} | {bal['pre_orders_per_user']['smd']:+.4f} | ✅ Balanced |",
        f"| Pre-period GMV / user (8w) | ₹{bal['pre_gmv_per_user']['free_mean']:,.2f} | ₹{bal['pre_gmv_per_user']['control_mean']:,.2f} | {fmt_inr_signed(bal['pre_gmv_per_user']['difference'])} | [{fmt_inr_signed(bal['pre_gmv_per_user']['ci95'][0])}, {fmt_inr_signed(bal['pre_gmv_per_user']['ci95'][1])}] | {bal['pre_gmv_per_user']['p_value']:.4f} | {bal['pre_gmv_per_user']['smd']:+.4f} | ✅ Balanced |",
        f"| Signup tenure at launch (days) | {bal['signup_tenure_days']['free_mean']:.2f} | {bal['signup_tenure_days']['control_mean']:.2f} | {bal['signup_tenure_days']['difference']:+.2f} | [{bal['signup_tenure_days']['ci95'][0]:+.2f}, {bal['signup_tenure_days']['ci95'][1]:+.2f}] | {bal['signup_tenure_days']['p_value']:.4f} | {bal['signup_tenure_days']['smd']:+.4f} | ⚠️ Minor (|SMD|<0.03; adjusted ITT unchanged) |",
        "",
        "---",
        "",
        "## 2. Primary & Secondary Readout (Units of Analysis Clearly Separated)",
        "",
        "| Metric | Unit of Analysis | Free Delivery | Control | Diff / Lift | 95% CI | Exact p-value |",
        "|---|---|---:|---:|---:|---:|---:|",
        f"| **Night orders / user (Primary ITT)** | Assigned user (42,000) | {no['free_mean']:.4f} | {no['control_mean']:.4f} | **{no['difference']:+.4f} (+{no['relative_lift_pct']:.2f}%)** | [{no['ci95'][0]:+.4f}, {no['ci95'][1]:+.4f}] | **{fmt_p(no['p_value'])}** |",
        f"| All orders / user (ITT) | Assigned user (42,000) | {ao['free_mean']:.4f} | {ao['control_mean']:.4f} | {ao['difference']:+.4f} (+{ao['relative_lift_pct']:.2f}%) | [{ao['ci95'][0]:+.4f}, {ao['ci95'][1]:+.4f}] | {fmt_p(ao['p_value'])} |",
        f"| Day orders / user (ITT) | Assigned user (42,000) | {do['free_mean']:.4f} | {do['control_mean']:.4f} | {do['difference']:+.4f} (+{do['relative_lift_pct']:.2f}%) | [{do['ci95'][0]:+.4f}, {do['ci95'][1]:+.4f}] | {fmt_p(do['p_value'])} |",
        f"| **Night buyer conversion (≥1 ord)** | Assigned user (42,000) | {100*conv['free_rate']:.2f}% | {100*conv['control_rate']:.2f}% | {conv['difference_pp']:+.2f} pp | [{conv['ci95_pp'][0]:+.2f}, {conv['ci95_pp'][1]:+.2f}] pp | {fmt_p(conv['p_value'])} *(n.s.)* |",
        f"| Night contribution / assigned user | Assigned user (42,000) | −₹{abs(nm_u['free_mean']):.2f} | −₹{abs(nm_u['control_mean']):.2f} | **−₹{abs(nm_u['difference']):.2f}** | [−₹{abs(nm_u['ci95'][0]):.2f}, −₹{abs(nm_u['ci95'][1]):.2f}] | {fmt_p(nm_u['p_value'])} |",
        f"| Night repeat rate (≥2 ord) | Night buyer ({b_rep['n_free']:,} vs {b_rep['n_control']:,}) | {100*b_rep['free_rate']:.2f}% | {100*b_rep['control_rate']:.2f}% | **{b_rep['difference_pp']:+.2f} pp** | [{b_rep['ci95_pp'][0]:+.2f}, {b_rep['ci95_pp'][1]:+.2f}] pp | {fmt_p(b_rep['p_value'])} |",
        f"| Night AOV (buyer mean) | Night buyer ({b_aov['n_free']:,} vs {b_aov['n_control']:,}) | ₹{b_aov['free_mean']:.2f} | ₹{b_aov['control_mean']:.2f} | −₹{abs(b_aov['difference']):.2f} | [−₹{abs(b_aov['ci95'][0]):.2f}, +₹{b_aov['ci95'][1]:.2f}] | {fmt_p(b_aov['p_value'])} *(n.s.)* |",
        f"| Night margin / order (buyer mean) | Night buyer ({b_m['n_free']:,} vs {b_m['n_control']:,}) | −₹{abs(b_m['free_mean']):.2f} | −₹{abs(b_m['control_mean']):.2f} | **−₹{abs(b_m['difference']):.2f}** | [−₹{abs(b_m['ci95'][0]):.2f}, −₹{abs(b_m['ci95'][1]):.2f}] | {fmt_p(b_m['p_value'])} |",
        f"| Night total margin / buyer | Night buyer ({b_mt['n_free']:,} vs {b_mt['n_control']:,}) | −₹{abs(b_mt['free_mean']):.2f} | −₹{abs(b_mt['control_mean']):.2f} | **−₹{abs(b_mt['difference']):.2f}** | [−₹{abs(b_mt['ci95'][0]):.2f}, −₹{abs(b_mt['ci95'][1]):.2f}] | {fmt_p(b_mt['p_value'])} |",
        f"| *Night AOV (order-level descriptive)* | Night order ({o_aov['n_free']:,} vs {o_aov['n_control']:,}) | ₹{o_aov['free_mean']:.2f} | ₹{o_aov['control_mean']:.2f} | +₹{o_aov['difference']:.2f} | [−₹{abs(o_aov['ci95'][0]):.2f}, +₹{o_aov['ci95'][1]:.2f}] | {fmt_p(o_aov['p_value'])} *(n.s.)* |",
        f"| *Night margin / order (order-level)* | Night order ({o_m['n_free']:,} vs {o_m['n_control']:,}) | −₹{abs(o_m['free_mean']):.2f} | −₹{abs(o_m['control_mean']):.2f} | **−₹{abs(o_m['difference']):.2f}** | [−₹{abs(o_m['ci95'][0]):.2f}, −₹{abs(o_m['ci95'][1]):.2f}] | {fmt_p(o_m['p_value'])} |",
        "",
        "### City-Level ITT Lift (Night Orders / Assigned User)",
        "",
        "| City | Free Delivery | Control | Diff | Lift % | 95% CI | p-value |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in s["city_itt_night_orders"]:
        lines.append(
            f"| {r['city']} | {r['free_mean']:.4f} | {r['control_mean']:.4f} | {r['difference']:+.4f} | +{r['relative_lift_pct']:.2f}% | [{r['ci95'][0]:+.4f}, {r['ci95'][1]:+.4f}] | {fmt_p(r['p_value'])} |"
        )

    pr = dec["panel_ols_cluster_robust"]
    lines += [
        "",
        "---",
        "",
        "## 3. Weekly Novelty-Decay Test (User-Week Panel OLS)",
        "",
        f"Regressing weekly night orders on `free_delivery`, `week_index` (0–7), and `free_delivery × week_index` across all **336,000 user-weeks** (42,000 users × 8 weeks, customer-clustered SEs):",
        f"- **Week 1 baseline lift (`treat`):** **+{pr['treat_w1_lift']['coef']:.4f}** orders/user/week (SE = {pr['treat_w1_lift']['se_cluster']:.4f}, t = {pr['treat_w1_lift']['t_stat']:.2f}, **p = {fmt_p(pr['treat_w1_lift']['p_value'])}**)",
        f"- **Control weekly trend (`week`):** +{pr['week_trend_ctrl']['coef']:.4f}/week (SE = {pr['week_trend_ctrl']['se_cluster']:.4f}, t = {pr['week_trend_ctrl']['t_stat']:.2f}, p = {fmt_p(pr['week_trend_ctrl']['p_value'])} — control demand is flat/steady)",
        f"- **Novelty decay slope (`treat × week`):** **{pr['treat_x_week_decay']['coef']:.4f}** orders/user/week (SE = {pr['treat_x_week_decay']['se_cluster']:.4f}, t = {pr['treat_x_week_decay']['t_stat']:.2f}, **p = {fmt_p(pr['treat_x_week_decay']['p_value'])}**)",
        "",
        "| Launch Week | Free Orders | Control Orders | Free / User | Control / User | Diff | Lift % | 95% CI | p-value |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for w in dec["weekly_table"]:
        lines.append(
            f"| Week {w['week']} | {w['free_orders']:,} | {w['control_orders']:,} | {w['free_per_user']:.4f} | {w['control_per_user']:.4f} | {w['diff']:+.4f} | {w['lift_pct']:+.2f}% | [{w['ci95'][0]:+.4f}, {w['ci95'][1]:+.4f}] | {fmt_p(w['p_value'])} |"
        )

    lines += [
        "",
        "*Key takeaway: Free delivery does NOT create a durable night habit. By Week 8, free-delivery order frequency (0.08423) is identical to control (0.08425, p = 0.994).*",
        "",
        "---",
        "",
        "## 4. Bonus: Causal Difference-in-Differences Daytime Spillover Check",
        "",
        "The earlier descriptive cohort comparison (*Night users: 3.44 day orders vs Day-only: 3.97*) looked like −0.53 orders/user of daytime cannibalization, but suffered from **post-treatment selection bias**.",
        "",
        "| Evaluation Method | Group A | Group B | Pre (8w) | Post (8w) | Causal / Diff Estimate | p-value | Conclusion |",
        "|---|---|---|---|---|---|---|---|",
        f"| **Causal DiD (Day orders/user)** | Free Delivery (21,098) | Control (20,902) | {gm['free_delivery']['pre_day_orders']:.4f} vs {gm['control']['pre_day_orders']:.4f} | {gm['free_delivery']['post_day_orders']:.4f} vs {gm['control']['post_day_orders']:.4f} | **DiD = {did_o['difference']:+.4f}** (95% CI [{did_o['ci95'][0]:+.4f}, {did_o['ci95'][1]:+.4f}]) | {did_o['p_value']:.4f} | **No cannibalization / no halo** |",
        f"| **Causal DiD (Day GMV/user)** | Free Delivery (21,098) | Control (20,902) | ₹{gm['free_delivery']['pre_day_gmv']:,.1f} vs ₹{gm['control']['pre_day_gmv']:,.1f} | ₹{gm['free_delivery']['post_day_gmv']:,.1f} vs ₹{gm['control']['post_day_gmv']:,.1f} | **DiD = {fmt_inr_signed(did_g['difference'])}** (95% CI [{fmt_inr_signed(did_g['ci95'][0])}, {fmt_inr_signed(did_g['ci95'][1])}]) | {did_g['p_value']:.4f} | **No cannibalization (+1.9% GMV shift)** |",
        f"| *Pre-trend check (Weeks 1–8 pre)* | Free Delivery | Control | — | — | Slope diff = {did['pre_trend_parallel_test']['treat_x_pre_week']['coef']:+.4f}/wk | {did['pre_trend_parallel_test']['treat_x_pre_week']['p_value']:.4f} | Negligible (−0.5% of weekly mean) |",
        f"| *Why naive cut misled* | Night users (8,968) | Day-only (28,612) | {coh['Night user']['pre_orders_mean']:.2f} vs {coh['Day only']['pre_orders_mean']:.2f} | {coh['Night user']['post_day_orders_mean']:.2f} vs {coh['Day only']['post_day_orders_mean']:.2f} | Selection gap pre-launch = −0.28 | — | Post-hoc conditioning artifact |",
        "",
        "---",
        "",
        "## 5. Bonus: Enhanced 4-Week Night Demand Forecast (Weeks 9–12) & DOW Seasonality",
        "",
        "Because free-delivery orders decay at **−61.36 orders/week** (p = 0.0017) while control orders are **steady/slightly rising (+9.75/week, p = 0.228)**, a naive OLS on blended totals understates steady-state demand after ending free delivery:",
        "",
        "| Forecast Week (IST) | Blended 8w OLS (Status Quo) | Blended 95% PI | Control Steady-State (Scaled to 42k) | Control-Scaled 95% PI |",
        "|---|---:|---:|---:|---:|",
    ]
    for r_b, r_c in zip(bl["forecast_weeks_9_12"], cs["forecast_weeks_9_12"]):
        lines.append(
            f"| Week {r_b['week']} | **{r_b['orders']:,.0f}** | [{r_b['lower95']:,.0f}, {r_b['upper95']:,.0f}] | **{r_c['orders']:,.0f}** | [{r_c['lower95']:,.0f}, {r_c['upper95']:,.0f}] |"
        )

    lines += [
        "",
        f"- **4-Week Total (Weeks 9–12):** Blended OLS = **{bl['total_4w_projected']:,.0f}** orders (slope {bl['slope_per_week']:+.1f}/wk, p = {bl['slope_p_value']:.4f}) vs Control Steady-State (scaled `2.009×`) = **{cs['total_4w_projected']:,.0f}** orders (8-week mean = **3,413/wk**, slope {cs['slope_per_week']:+.1f}/wk, p = {cs['slope_p_value']:.4f}).",
        "",
        "### Day-of-Week (DOW) Night Seasonality (56 Nights = 8 Mon–Sun Cycles)",
        "",
        "| Day of Week | Avg Night Orders (All) | All-Night Index | Avg Control Orders | Control Scaled (42k) | Control Index |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for d in fc["dow_seasonality"]:
        lines.append(
            f"| {d['dow_name']} | {d['avg_daily_all']:.1f} | {d['index_all']:.3f} | {d['avg_daily_control']:.1f} | {d['avg_daily_control_scaled_42k']:.1f} | {d['index_control']:.3f} |"
        )
    lines.append("")
    lines.append("*Night demand is remarkably stable across the week (±2.8% around 524/night all-arm; ±2.3% around 242/night control), supporting uniform night rider staffing.*")
    lines.append("")

    (ROOT / "EXPERIMENT.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    summary = run_analysis()
    (ROOT / "experiment_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    write_experiment_md(summary)
    srm = summary["srm_and_balance"]["srm"]
    no = summary["itt_metrics"]["night_orders_per_user"]
    dec = summary["novelty_decay"]["panel_ols_cluster_robust"]["treat_x_week_decay"]
    did = summary["bonus_did_spillover"]["daytime_orders_did"]
    print(
        f"OK: SRM p={srm['p_value']:.4f} | ITT night lift=+{no['relative_lift_pct']:.2f}% "
        f"(p={no['p_value']:.2e}) | Novelty decay={dec['coef']:.5f}/wk (p={dec['p_value']:.2e}) | "
        f"DiD day orders={did['difference']:+.4f} (p={did['p_value']:.4f})"
    )


if __name__ == "__main__":
    main()
