"""What-if P&L by city, plus the bonus work: habit, daytime spillover and the 4-week forecast."""
import numpy as np
import pandas as pd

from common import CITIES, NIGHTS, OUT, STORE_COST, build, save_json, welch
from experiment import user_table


def scenarios(con, u: pd.DataFrame) -> dict:
    """If everyone paid the Rs 25 fee, demand should look like the control group's.
    Scale each city's control users to all its users, then charge full store cost.
    Uncertainty: bootstrap control users within city (2,000 draws)."""
    rng = np.random.default_rng(11)
    out, draws = {}, {}
    for city in CITIES:
        ctl = u[(u.city == city) & (u.grp == "control")]
        n_all, n = int((u.city == city).sum()), len(ctl)
        m, k = ctl.margin_before_store.to_numpy(), ctl.night_orders.to_numpy()
        w = rng.multinomial(n, np.full(n, 1 / n), size=2000)
        dm, dk = w @ m / n * n_all, w @ k / n * n_all
        orders, before = k.mean() * n_all, m.mean() * n_all
        unit = before / orders
        fixed4 = 4 * NIGHTS * STORE_COST
        out[city] = {
            "orders": orders, "orders_per_store_night": orders / (4 * NIGHTS), "margin_before_store_per_order": unit,
            "breakeven_orders_per_store_night": STORE_COST / unit,
            "pnl_4_stores": before - fixed4, "lo": np.percentile(dm - fixed4, 2.5), "hi": np.percentile(dm - fixed4, 97.5),
            "margin_per_order": (before - fixed4) / orders,
            "margin_lo": np.percentile((dm - fixed4) / dk, 2.5), "margin_hi": np.percentile((dm - fixed4) / dk, 97.5),
            "prob_positive": float((dm > fixed4).mean()),
            "pnl_2_stores": before - fixed4 / 2, "breakeven_retention_2_stores": fixed4 / 2 / before,
            "pnl_2_stores_by_retention": {f"{r:.0%}": before * r - fixed4 / 2 for r in (1.0, 0.9, 0.8, 0.7)},
            "fee_needed_4_stores": 25 + fixed4 / orders - unit,
        }
        draws[city] = dm
    fixed4 = 4 * NIGHTS * STORE_COST

    def total(stores: dict, keep=1.0) -> dict:
        p = sum((out[c]["pnl_4_stores"] + fixed4) * (keep if s < 4 else 1) - s * NIGHTS * STORE_COST for c, s in stores.items())
        d = sum(draws[c] * (keep if s < 4 else 1) - s * NIGHTS * STORE_COST for c, s in stores.items())
        return {"stores": sum(stores.values()), "pnl": p, "lo": np.percentile(d, 2.5), "hi": np.percentile(d, 97.5)}
    actual = con.execute("SELECT sum(margin) FROM launch_orders WHERE band = 'Night'").fetchall()[0][0]
    two = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}
    plans = {
        "Today: half of users get free delivery, 16 stores": {"stores": 16, "pnl": actual, "lo": None, "hi": None},
        "Fee for everyone, 16 stores": total({c: 4 for c in CITIES}),
        "Fee for everyone, Bengaluru and Mumbai only": total({"Bengaluru": 4, "Mumbai": 4}),
        "Fee, Gurugram and Hyderabad on 2 stores each, all orders kept": total(two),
        "Same, but 20% of Gurugram and Hyderabad orders lost": total(two, 0.8),
        "Close nights everywhere": {"stores": 0, "pnl": 0.0, "lo": None, "hi": None},
    }
    # The cost sheet leaves refunds out. Show both ends: lose only the 22% margin, or the whole refund.
    for city, refund in con.execute("""SELECT city, sum(refund_gmv)::DOUBLE / count(*) FROM launch_orders
            WHERE band = 'Night' AND experiment_group = 'control' GROUP BY 1""").fetchall():
        out[city]["refund_per_order"] = refund
        out[city]["margin_if_refund_margin_lost"] = out[city]["margin_per_order"] - 0.22 * refund
        out[city]["margin_if_full_refund_lost"] = out[city]["margin_per_order"] - refund
    return {"by_city": out, "plans": plans}


def habit(con, u: pd.DataFrame) -> dict:
    """Do night buyers come back, and do nights change daytime ordering?"""
    r = con.sql("""
        WITH f AS (SELECT customer_id, min(week) AS w0 FROM launch_orders WHERE band = 'Night' GROUP BY 1),
             a AS (SELECT DISTINCT customer_id, week FROM launch_orders WHERE band = 'Night'),
             k AS (SELECT unnest(range(0, 8)) AS k),
             base AS (SELECT k.k, count(*) AS n FROM f CROSS JOIN k WHERE f.w0 + k.k <= 16 GROUP BY 1)
        SELECT a.week - f.w0 AS weeks_after_first, count(*) AS active, any_value(b.n) AS eligible, 100.0 * count(*) / any_value(b.n) AS pct
        FROM a JOIN f USING (customer_id) JOIN base b ON b.k = a.week - f.w0 GROUP BY 1 ORDER BY 1""").df()
    r.to_csv(OUT / "night_retention.csv", index=False, float_format="%.3f")
    by_group = con.sql("""
        WITH f AS (SELECT customer_id, experiment_group AS g, min(week) AS w0 FROM launch_orders WHERE band = 'Night' GROUP BY 1, 2),
             a AS (SELECT DISTINCT customer_id, week FROM launch_orders WHERE band = 'Night'),
             pairs AS (SELECT f.g, f.customer_id, w.week, w.week - f.w0 AS k FROM f CROSS JOIN (SELECT unnest(range(9, 17)) AS week) w WHERE w.week > f.w0)
        SELECT g, CASE WHEN k <= 3 THEN 'weeks_1_3' ELSE 'weeks_4_7' END AS period, 100.0 * count(a.customer_id) / count(*) AS pct
        FROM pairs LEFT JOIN a USING (customer_id, week) GROUP BY 1, 2 ORDER BY 1, 2""").df()
    nb, no = u[u.night_buyer == 1], u[u.night_buyer == 0]
    f, c = u[u.grp == "free_delivery"], u[u.grp == "control"]
    did = lambda a, b: welch(a.day_orders - a.pre_orders, b.day_orders - b.pre_orders)
    return {
        "night_buyers": {"n": len(nb), "pre": nb.pre_orders.mean(), "post": nb.day_orders.mean()},
        "others": {"n": len(no), "pre": no.pre_orders.mean(), "post": no.day_orders.mean()},
        "did_night_vs_others": did(nb, no), "did_free_vs_control": did(f, c),
        "retention_pct": dict(zip(r.weeks_after_first.astype(int).astype(str), r.pct)),
        "retention_by_group": {f"{x.g}_{x.period}": x.pct for x in by_group.itertuples()},
    }


def order_size(con) -> pd.DataFrame:
    """Margin by basket size for night orders that paid the Rs 25 fee, before store cost."""
    t = con.sql("""
        WITH o AS (SELECT gmv::DOUBLE AS gmv, margin_before_store AS m FROM launch_orders WHERE band = 'Night' AND experiment_group = 'control')
        SELECT CASE WHEN gmv < 200 THEN 'Under ₹200' WHEN gmv < 300 THEN '₹200 to 300' WHEN gmv < 400 THEN '₹300 to 400'
                    WHEN gmv < 500 THEN '₹400 to 500' WHEN gmv < 700 THEN '₹500 to 700' ELSE '₹700 and over' END AS order_size,
               count(*) AS orders, 100.0 * count(*) / sum(count(*)) OVER () AS share_of_orders, avg(m) AS margin_before_store,
               100.0 * sum(m) / sum(sum(m)) OVER () AS share_of_margin
        FROM o GROUP BY 1 ORDER BY min(gmv)""").df()
    t.to_csv(OUT / "margin_by_order_size.csv", index=False, float_format="%.4f", encoding="utf-8")
    return t


def forecast(con) -> dict:
    """Weekly night orders for the 4 weeks after the data ends, with the waiver and without it."""
    wk = con.sql("""SELECT week, experiment_group AS grp, count(*) AS n FROM launch_orders WHERE band = 'Night'
        GROUP BY 1, 2""").df().pivot(index="week", columns="grp", values="n")
    n = con.execute("SELECT experiment_group, count(*) FROM assignment GROUP BY 1").fetchall()
    n_all, n_ctl = sum(x[1] for x in n), dict(n)["control"]
    total = wk.sum(axis=1).to_numpy(float)

    def linear(y, h):
        b = np.polyfit(np.arange(len(y)), y, 1)
        return np.polyval(b, len(y) + np.arange(h))
    methods = {"mean of last 4 weeks": lambda y, h: np.full(h, y[-4:].mean()),
               "last week repeated": lambda y, h: np.full(h, y[-1]),
               "straight-line trend": linear}
    res = {"weeks": ["23 Nov", "30 Nov", "7 Dec", "14 Dec"], "scenarios": {}}
    for name, y in {"waiver_stays": total, "fee_for_everyone": wk["control"].to_numpy(float) * n_all / n_ctl}.items():
        # Rolling backtest: stand at the end of launch week 3, 4, ... 7 and forecast up to 4 weeks ahead
        errs = {k: np.concatenate([fn(y[:o], min(4, 8 - o)) - y[o:o + 4] for o in range(3, 8)]) for k, fn in methods.items()}
        mape = {k: float(np.mean(np.abs(e) / np.concatenate([y[o:o + 4] for o in range(3, 8)])) * 100) for k, e in errs.items()}
        best = min(mape, key=mape.get)
        point = methods[best](y, 4)
        half = 2 * float(np.sqrt(np.mean(errs[best] ** 2)))      # about 95%, from the backtest errors
        res["scenarios"][name] = {"history": y.tolist(), "backtest_mape_pct": mape, "method": best, "point": point.tolist(),
                                  "lo": (point - half).tolist(), "hi": (point + half).tolist(), "total": float(point.sum())}
    dow = con.sql("""SELECT dayname(order_date) AS day, isodow(order_date) AS d, count(*) / 8 AS n FROM launch_orders
        WHERE band = 'Night' GROUP BY 1, 2 ORDER BY 2""").df()
    res["orders_per_night_by_weekday"] = dict(zip(dow.day, dow.n))
    return res


def main() -> None:
    con = build()
    u = user_table(con)
    s, h, fc = scenarios(con, u), habit(con, u), forecast(con)
    print(order_size(con).to_string())
    save_json("scenarios.json", s)
    save_json("habit.json", h)
    save_json("forecast.json", fc)
    print(pd.DataFrame(s["by_city"]).drop("pnl_2_stores_by_retention").to_string())
    print({c: v["pnl_2_stores_by_retention"] for c, v in s["by_city"].items()})
    print(pd.DataFrame(s["plans"]).T.to_string())
    print(h, fc, sep="\n")


if __name__ == "__main__":
    main()
