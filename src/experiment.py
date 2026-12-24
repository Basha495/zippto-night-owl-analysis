"""Experiment readout: free delivery vs control. Unit of analysis = assigned user unless stated."""
import numpy as np
import pandas as pd
from scipy import stats

from common import OUT, build, lift_ci, save_json, welch

METRICS = {
    "night_orders": "Night orders per user",
    "night_buyer": "Conversion: placed a night order",
    "margin_before_store": "Night margin before store cost, per user (INR)",
    "day_orders": "Day orders per user",
    "day_margin": "Day margin per user (INR)",
    "net_margin": "Night + day margin before store cost, per user (INR)",
}


def user_table(con) -> pd.DataFrame:
    """One row per assigned user, including those who never ordered."""
    weekly = ", ".join(f"count(o.order_id) FILTER (WHERE o.band='Night' AND o.week={w}) AS w{w}" for w in range(9, 17))
    return con.sql(f"""
        SELECT a.customer_id, a.experiment_group AS grp, c.city,
               date_diff('day', c.signup_date, DATE '2026-09-28') AS tenure,
               count(o.order_id) FILTER (WHERE NOT o.since_launch) AS pre_orders,
               coalesce(sum(o.gmv) FILTER (WHERE NOT o.since_launch), 0)::DOUBLE AS pre_gmv,
               count(o.order_id) FILTER (WHERE o.band='Night') AS night_orders,
               (count(o.order_id) FILTER (WHERE o.band='Night') > 0)::INT AS night_buyer,
               coalesce(sum(o.gmv) FILTER (WHERE o.band='Night'), 0)::DOUBLE AS night_gmv,
               coalesce(sum(o.margin_before_store) FILTER (WHERE o.band='Night'), 0)::DOUBLE AS margin_before_store,
               coalesce(sum(o.margin) FILTER (WHERE o.band='Night'), 0)::DOUBLE AS margin_full,
               count(o.order_id) FILTER (WHERE o.band='Day' AND o.since_launch) AS day_orders,
               coalesce(sum(o.margin) FILTER (WHERE o.band='Day' AND o.since_launch), 0)::DOUBLE AS day_margin,
               {weekly}
        FROM assignment a JOIN customers c USING (customer_id) LEFT JOIN order_economics o USING (customer_id)
        GROUP BY ALL ORDER BY 1""").df().assign(net_margin=lambda d: d.margin_before_store + d.day_margin)


def ratio_diff(f, c, num, den):
    """Order-level mean (sum num / sum den) per group with user-clustered (delta method) SEs."""
    def est(d):
        r = d[num].sum() / d[den].sum()
        e = d[num] - r * d[den]
        return r, e.var(ddof=1) * len(d) / d[den].sum() ** 2
    (rf, vf), (rc, vc) = est(f), est(c)
    se = np.sqrt(vf + vc)
    return dict(free=rf, control=rc, diff=rf - rc, lo=rf - rc - 1.96 * se, hi=rf - rc + 1.96 * se,
                p=float(2 * stats.norm.sf(abs(rf - rc) / se)))


def main() -> None:
    con = build()
    u = user_table(con)
    f, c = u[u.grp == "free_delivery"], u[u.grp == "control"]
    res = {"n": {"free": len(f), "control": len(c)}}

    # 1. Was the split random?
    chi = stats.chisquare([len(f), len(c)])
    city = stats.chi2_contingency(pd.crosstab(u.city, u.grp))
    res["checks"] = {"srm_p": float(chi.pvalue), "city_mix_p": float(city.pvalue)}
    for m in ("pre_orders", "pre_gmv", "tenure"):
        w = welch(f[m], c[m])
        res["checks"][m] = {**w, "smd": w["diff"] / np.sqrt((f[m].var() + c[m].var()) / 2)}

    # 2. Effects, per assigned user (intention to treat)
    res["effects"] = {m: {"label": lab, **welch(f[m], c[m]), **lift_ci(f[m], c[m])} for m, lab in METRICS.items()}
    # Holm adjustment: six metrics were looked at
    ps = sorted((v["p"], k) for k, v in res["effects"].items())
    running = 0.0
    for i, (p, k) in enumerate(ps):
        running = max(running, min(1.0, p * (len(ps) - i)))
        res["effects"][k]["p_holm"] = running
    # Among buyers only. Descriptive: free delivery can change who becomes a buyer.
    fb, cb = f[f.night_buyer == 1], c[c.night_buyer == 1]
    res["buyers"] = {
        "frequency": {"label": "Frequency: night orders per night buyer", **welch(fb.night_orders, cb.night_orders)},
        "aov": {"label": "Night AOV (INR)", **ratio_diff(f, c, "night_gmv", "night_orders")},
        "margin_before_store": {"label": "Margin per night order, before store cost (INR)", **ratio_diff(f, c, "margin_before_store", "night_orders")},
        "margin_full": {"label": "Margin per night order, after store cost (INR)", **ratio_diff(f, c, "margin_full", "night_orders")},
        "repeat": {"label": "Night repeat rate (2+ orders)", **welch(fb.night_orders >= 2, cb.night_orders >= 2)},
    }

    # 3. Do two other methods agree with the headline?
    X = np.column_stack([np.ones(len(u)), u.grp == "free_delivery", u.pre_orders, u.tenure,
                         *[(u.city == k) for k in ("Mumbai", "Gurugram", "Hyderabad")]]).astype(float)
    y = u.night_orders.to_numpy(float)
    inv = np.linalg.inv(X.T @ X)
    beta = inv @ X.T @ y
    e = y - X @ beta
    se = np.sqrt((inv @ (X.T * e ** 2) @ X @ inv)[1, 1])
    res["robust"] = {"adjusted_diff": beta[1], "adjusted_lo": beta[1] - 1.96 * se, "adjusted_hi": beta[1] + 1.96 * se}
    rng = np.random.default_rng(7)
    t = (u.grp == "free_delivery").to_numpy()
    # Shuffling group labels is the same as drawing the treated users' order counts
    # from a multivariate hypergeometric, which needs no loop.
    vals, counts = np.unique(y, return_counts=True)
    s = rng.multivariate_hypergeometric(counts, t.sum(), size=20000) @ vals
    perm = s / t.sum() - (y.sum() - s) / (~t).sum()
    obs = y[t].mean() - y[~t].mean()
    res["robust"]["permutation_p"] = (1 + int((np.abs(perm) >= abs(obs)).sum())) / 20001

    # 4. Novelty: does the lift fade?
    weeks = [f"w{w}" for w in range(9, 17)]
    rows = [{"launch_week": i + 1, **welch(f[w], c[w]), **lift_ci(f[w], c[w])} for i, w in enumerate(weeks)]
    pd.DataFrame(rows).to_csv(OUT / "experiment_weekly.csv", index=False, float_format="%.6f")
    slope = np.arange(8) - 3.5
    slope = slope / (slope ** 2).sum()                       # each user's own weekly trend
    trend = welch(f[weeks].to_numpy() @ slope, c[weeks].to_numpy() @ slope)
    halves = {}
    for name, ws in {"first4": weeks[:4], "last4": weeks[4:], "last2": weeks[6:]}.items():
        a, b = f[ws].sum(axis=1), c[ws].sum(axis=1)
        halves[name] = {**welch(a, b), **lift_ci(a, b)}
    res["novelty"] = {"trend_in_lift_per_week": trend, **halves}

    # 5. Lift by city, and the lift the waiver would have needed to pay for itself
    res["by_city"] = {k: {**welch(f[f.city == k].night_orders, c[c.city == k].night_orders),
                          **lift_ci(f[f.city == k].night_orders, c[c.city == k].night_orders)} for k in sorted(u.city.unique())}
    b = res["buyers"]["margin_before_store"]
    res["breakeven_lift_pct"] = 100 * (b["control"] / b["free"] - 1)
    res["waiver_cost_8w"] = -res["effects"]["margin_before_store"]["diff"] * len(f)
    pooled = np.sqrt(f.night_orders.var() / len(f) + c.night_orders.var() / len(c))
    res["mde_pct"] = 100 * 2.8 * pooled / c.night_orders.mean()
    save_json("experiment.json", res)

    ef = res["effects"]
    for k, v in {**ef, **res["buyers"]}.items():
        print(f"{k:22s} free {v['free']:.4f} ctl {v['control']:.4f} diff {v['diff']:+.4f} [{v['lo']:+.4f},{v['hi']:+.4f}] p={v['p']:.2g} lift {v.get('lift', float('nan')):.2f} [{v.get('lift_lo', float('nan')):.1f},{v.get('lift_hi', float('nan')):.1f}] holm {v.get('p_holm')}")
    print(res["checks"], res["robust"], res["novelty"], res["breakeven_lift_pct"], res["waiver_cost_8w"], res["mde_pct"], sep="\n")


if __name__ == "__main__":
    main()
