"""Zippto Night Owl dashboard. Run: streamlit run dashboard.py

Reads only files committed to the repo (app_data/ and outputs/), so it runs on Streamlit Cloud as is.
"""
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ask
from metrics import METRICS, ROOT, build_sql, connect, fmt

INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
BAND = {"Night": "#257de0", "Day": "#f47230"}
GROUP = {"free_delivery": "#00b894", "control": "#6a4ce2"}
GROUP_NAME = {"free_delivery": "Free delivery", "control": "Control (₹25 fee)"}
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
BANDS = ["00-02 Night", "02-04 Night", "06-12 Morning", "12-17 Afternoon", "17-22 Evening", "22-24 Late evening"]
KPIS = ["orders", "gmv", "aov", "margin", "repeat_rate", "on_time"]
NIGHTS, STORE_COST = 56, 2300

st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")


@st.cache_resource
def database():
    return connect()


@st.cache_data
def load(name: str):
    path = ROOT / name
    return pd.read_csv(path) if name.endswith(".csv") else json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(max_entries=300, show_spinner=False)
def run(sql: str) -> pd.DataFrame:
    return database().cursor().execute(sql).df()


def quote(values) -> str:
    return ", ".join(f"'{v}'" for v in values)


def style(fig, height=300, prefix="", suffix="", legend=True):
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=30 if legend else 8, b=8), plot_bgcolor="white", paper_bgcolor="white",
                      font=dict(color=MUTED, size=13), hovermode="x unified", showlegend=legend,
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title=None), separators=".,")
    fig.update_xaxes(showgrid=False, linecolor=GRID, title=None)
    fig.update_yaxes(gridcolor=GRID, zeroline=True, zerolinecolor="#b0b0b0", tickprefix=prefix, ticksuffix=suffix, title=None)
    return fig


def show(fig, key):
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False}, key=key)


def lines(df, metric, by, colors, names=None, prefix="", suffix=""):
    fig = go.Figure()
    for k, color in colors.items():
        d = df[df[by] == k]
        if len(d):
            fig.add_scatter(x=d.label, y=d[metric], name=(names or {}).get(k, k), mode="lines+markers",
                            line=dict(color=color, width=2), marker=dict(size=8, line=dict(color="white", width=2)),
                            hovertemplate=prefix + ("%{y:,.0f}" if metric == "orders" else "%{y:,.1f}") + suffix)
    return style(fig, prefix=prefix, suffix=suffix)


def pretty(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for c in out.columns:
        if c in METRICS:
            out[c] = [fmt(c, v) for v in out[c]]
    names = {"arm": "Experiment group", "band": "Night or day", "city": "City", "store": "Store", "week": "Week", "date": "Date",
             "hour_band": "Hour band", "hour": "Hour", "promo": "Promo code"}
    return out.rename(columns={**{m: METRICS[m][0] for m in METRICS}, **names})


# ---------------------------------------------------------------- header and filters
st.title("Zippto Night Owl")
st.markdown("Midnight to 4 AM delivery, launched 28 September 2026. **Nights lost ₹6.3 lakh in 8 weeks. Free delivery is the wrong fix; store density is the right one.**")

label = {w: f"W{w} ({pd.Timestamp('2026-08-03') + pd.Timedelta(weeks=w - 1):%d %b})" for w in range(1, 17)}
f1, f2, f3, f4 = st.columns([1.2, 1.4, 1.5, 1.2])
city = f1.multiselect("City", CITIES, placeholder="All cities")
band = f2.multiselect("Hour band", BANDS, placeholder="All hours", help="Night is 00:00 to 04:00 IST. No orders exist from 04:00 to 06:00.")
week = f3.select_slider("Weeks", options=list(label), value=(9, 16), format_func=label.get, help="Nights launched in week 9.")
group = f4.multiselect("Experiment group", list(GROUP), format_func=GROUP_NAME.get, placeholder="Both groups")

where = [f"week BETWEEN {week[0]} AND {week[1]}"]
if city:
    where.append(f"city IN ({quote(city)})")
if band:
    where.append(f"hour_band IN ({quote(band)})")
if group:
    where.append(f"experiment_group IN ({quote(group)})")
where = " AND ".join(where)

tabs = st.tabs(["Overview", "Drill-down", "Experiment", "Decision", "Ask the data", "Definitions"])
total = run(build_sql(KPIS, [], where)).iloc[0]
empty = not total.orders

# ---------------------------------------------------------------- overview
with tabs[0]:
    if empty:
        st.info("No orders match these filters. Night orders only exist from week 9.")
    else:
        for col, m in zip(st.columns(6), KPIS):
            value = f"₹{total[m] / 1e7:.2f} cr" if m == "gmv" and total[m] >= 1e7 else fmt(m, total[m])
            col.metric(METRICS[m][0], value)
        split = run(build_sql(KPIS + ["minutes", "refund_rate"], ["band"], where, "band DESC"))
        st.dataframe(pretty(split), hide_index=True, use_container_width=True)
        st.caption("Night looks more on time only because night orders are promised in 15 minutes and day orders in 10. Compare the delivery minutes.")

        wk = run(build_sql(["orders", "margin", "aov", "on_time"], ["week", "band"], where)).assign(label=lambda d: d.week.map(label))
        a, b = st.columns(2)
        with a:
            st.subheader("Orders per week")
            fig = lines(wk, "orders", "band", BAND)
            fig.update_yaxes(rangemode="tozero")
            show(fig, "w_orders")
        with b:
            st.subheader("Margin per order")
            show(lines(wk, "margin", "band", BAND, prefix="₹"), "w_margin")
        a, b = st.columns(2)
        with a:
            st.subheader("Average order value")
            fig = lines(wk, "aov", "band", BAND, prefix="₹")
            fig.update_yaxes(rangemode="tozero")
            show(fig, "w_aov")
        with b:
            st.subheader("On-time %")
            fig = lines(wk, "on_time", "band", BAND, suffix="%")
            fig.update_yaxes(range=[0, 100])
            show(fig, "w_ontime")

        st.subheader("Margin per order by hour band and city")
        hb = run(build_sql(["margin"], ["hour_band", "city"], where)).pivot(index="hour_band", columns="city", values="margin")
        hb = hb[[c for c in CITIES if c in hb]]
        hb["All shown"] = run(build_sql(["margin"], ["hour_band"], where)).set_index("hour_band").margin
        hb.index.name = "Hour band"
        st.dataframe(hb.style.format(lambda v: fmt("margin", v)).map(lambda v: "color: #b3261e; font-weight: 600" if v < 0 else ""),
                     use_container_width=True)

# ---------------------------------------------------------------- drill-down
with tabs[1]:
    st.markdown("Pick a city, then a store, then a week, down to single orders. The filters above still apply.")
    a, b, c = st.columns(3)
    d_city = a.selectbox("City", ["All"] + [x for x in CITIES if not city or x in city], key="d_city")
    level, dw = "city", where
    d_store = d_week = "All"
    if d_city != "All":
        dw += f" AND city = '{d_city}'"
        level = "store"
        stores = run(f"SELECT DISTINCT store_id FROM orders WHERE {dw} ORDER BY 1").store_id.tolist()
        d_store = b.selectbox("Store", ["All"] + stores, key="d_store")
        if d_store != "All":
            dw += f" AND store_id = '{d_store}'"
            level = "week"
            d_week = c.selectbox("Week", ["All"] + [w for w in label if week[0] <= w <= week[1]], format_func=lambda w: label.get(w, w), key="d_week")
            if d_week != "All":
                dw += f" AND week = {d_week}"
                level = "date"
    if empty:
        st.info("No orders match these filters.")
    else:
        t = run(build_sql(KPIS + ["pnl"], [level], dw))
        if level == "week":
            t["week"] = t.week.map(label)
        if level == "date":
            t["date"] = pd.to_datetime(t.date).dt.strftime("%a %d %b")
        fig = go.Figure(go.Bar(x=t[level], y=t.margin, marker=dict(color=BAND["Night"], cornerradius=4), width=0.2,
                               hovertemplate="₹%{y:,.2f}<extra></extra>"))
        st.subheader(f"Margin per order by {level}")
        show(style(fig, 260, prefix="₹", legend=False), "drill")
        st.dataframe(pretty(t), hide_index=True, use_container_width=True)
        if d_store != "All":
            st.subheader("Orders")
            detail = run(f"""SELECT order_no, strftime(ts_ist, '%d %b %H:%M') AS placed_ist, hour_band, experiment_group, gmv, discount, delivery_fee,
                promo_code, refund_gmv, promised_minutes, delivered_minutes, rider_cost, round(store_cost, 2) AS store_cost, round(margin, 2) AS margin
                FROM orders WHERE {dw} ORDER BY ts_ist LIMIT 2000""")
            st.dataframe(detail, hide_index=True, use_container_width=True, height=320)
            st.caption(f"{len(detail):,} orders shown (limit 2,000).")

# ---------------------------------------------------------------- experiment
with tabs[2]:
    e = load("outputs/experiment.json")
    night = e["effects"]["night_orders"]
    st.subheader("Free delivery buys more orders, but the lift fades and never covers its cost")
    a, b, c, d = st.columns(4)
    a.metric("Lift in night orders per user", f"+{night['lift']:.1f}%", help=f"95% CI {night['lift_lo']:.1f}% to {night['lift_hi']:.1f}%")
    b.metric("Lift in the last 2 weeks", f"+{e['novelty']['last2']['lift']:.1f}%", help="95% CI includes zero")
    c.metric("Lift needed to break even", f"+{e['breakeven_lift_pct']:.0f}%")
    d.metric("Cost of the waiver, 8 weeks", f"₹{e['waiver_cost_8w'] / 1e5:.2f} lakh")

    wkly = load("outputs/experiment_weekly.csv")
    x = [f"Week {w}" for w in wkly.launch_week]
    fig = go.Figure(go.Scatter(x=x, y=wkly.lift, mode="lines+markers", name="Lift", line=dict(color=GROUP["free_delivery"], width=2), marker=dict(size=9),
                               error_y=dict(type="data", symmetric=False, array=wkly.lift_hi - wkly.lift, arrayminus=wkly.lift - wkly.lift_lo, color="#9c9c9c", thickness=1.5, width=0),
                               hovertemplate="%{y:.1f}%"))
    fig.add_hline(y=e["breakeven_lift_pct"], line=dict(color=MUTED, dash="6px,4px", width=1.5),
                  annotation_text=f"Needed to pay for the waiver: {e['breakeven_lift_pct']:.0f}%", annotation_position="top right")
    st.markdown("**Lift in night orders per user, by launch week** (bars show 95% confidence intervals, all cities)")
    show(style(fig, 320, suffix="%", legend=False), "novelty")

    st.markdown("**Night orders by group for the cities and weeks selected above**")
    users = load("app_data/assigned_users.csv")
    users = users[users.city.isin(city or CITIES)].groupby("experiment_group").assigned_users.sum()
    w = f"band = 'Night' AND week BETWEEN {week[0]} AND {week[1]}" + (f" AND city IN ({quote(city)})" if city else "")
    g = run(f"""SELECT experiment_group, count(*) AS n, count(DISTINCT customer_no) AS buyers, avg(gmv) AS aov, avg(margin + store_cost) AS before_store,
        avg(margin) AS margin FROM orders WHERE {w} GROUP BY 1 ORDER BY 1 DESC""").set_index("experiment_group")
    if len(g):
        st.dataframe(pd.DataFrame({"Group": [GROUP_NAME[i] for i in g.index], "Assigned users": users[g.index].values,
                                   "Night orders": g.n.values, "Night orders per user": (g.n / users[g.index]).round(4).values,
                                   "Conversion %": (100 * g.buyers / users[g.index]).round(2).values, "Orders per buyer": (g.n / g.buyers).round(2).values,
                                   "Night AOV (₹)": g.aov.round(2).values, "Margin before store cost (₹)": g.before_store.round(2).values,
                                   "Margin per order (₹)": g.margin.round(2).values}), hide_index=True, use_container_width=True)
    st.markdown("**Full readout, per assigned user, all cities and weeks**")
    st.dataframe(pd.DataFrame([{"Metric": v["label"], "Free delivery": round(v["free"], 4), "Control": round(v["control"], 4), "Difference": round(v["diff"], 4),
                                "95% CI": f"{v['lo']:.4f} to {v['hi']:.4f}", "p (Holm-adjusted)": "<0.001" if v["p_holm"] < .001 else f"{v['p_holm']:.3f}"}
                               for v in e["effects"].values()]), hide_index=True, use_container_width=True)
    st.caption(f"The split is sound: group sizes p = {e['checks']['srm_p']:.2f}, city mix p = {e['checks']['city_mix_p']:.2f}, pre-launch orders p = {e['checks']['pre_orders']['p']:.2f}.")

# ---------------------------------------------------------------- decision
with tabs[3]:
    s, fc = load("outputs/scenarios.json"), load("outputs/forecast.json")
    st.subheader("What each plan would have earned over the 8 weeks")
    plans = pd.DataFrame(s["plans"]).T.iloc[::-1]
    fig = go.Figure(go.Bar(y=plans.index, x=plans.pnl / 1e5, orientation="h", width=0.5, text=[f"₹{v / 1e5:+.1f} lakh".replace("₹-", "−₹").replace("₹+", "₹") for v in plans.pnl],
                           textposition="outside", cliponaxis=False, marker=dict(color=["#257de0" if v >= 0 else "#ec4647" for v in plans.pnl], cornerradius=4), hovertemplate="%{text}<extra></extra>"))
    style(fig, 330, legend=False)
    fig.update_layout(hovermode="closest", margin=dict(l=8, r=80, t=8, b=8))
    fig.update_xaxes(tickprefix="₹", ticksuffix=" lakh", showgrid=True, gridcolor=GRID, range=[-8, 3])
    fig.update_yaxes(tickprefix="", automargin=True)
    show(fig, "plans")
    st.caption("Plans with the fee assume everyone behaves like the control group. That is what the experiment measured. How many orders survive a store closure has not been measured, so test it below.")

    st.subheader("Try it: stores and orders kept")
    result, cols = [], st.columns(4)
    for col, k in zip(cols, CITIES):
        v = s["by_city"][k]
        n = col.slider(f"{k}: night stores", 0, 4, 4 if k in CITIES[:2] else 2, key=f"n_{k}")
        keep = col.slider("Orders kept, %", 50, 100, 100 if n == 4 else 90, step=5, key=f"k_{k}", disabled=n in (0, 4)) / 100
        keep = 0 if n == 0 else 1 if n == 4 else keep
        orders = v["orders"] * keep
        pnl = orders * v["margin_before_store_per_order"] - n * NIGHTS * STORE_COST
        result.append(pnl)
        col.metric("8-week result", fmt("pnl", pnl))
        col.caption(f"{orders / (n * NIGHTS):.0f} orders per store per night; needs {v['breakeven_orders_per_store_night']:.0f}" if n else "Closed at night")
    st.metric("Total, all cities, ₹25 fee for everyone", fmt("pnl", sum(result)))

    st.subheader("Night orders: next 4 weeks")
    fig = go.Figure()
    hist = [f"W{w}" for w in range(9, 17)]
    for key, name, color in [("waiver_stays", "Waiver stays for half of users", GROUP["free_delivery"]), ("fee_for_everyone", "₹25 fee for everyone", GROUP["control"])]:
        r = fc["scenarios"][key]
        fig.add_scatter(x=hist, y=r["history"], name=name, legendgroup=key, line=dict(color=color, width=2), mode="lines", hovertemplate="%{y:,.0f}")
        fig.add_scatter(x=[f"W{w}" for w in range(17, 21)], y=r["point"], name=f"{name}: forecast", legendgroup=key, mode="lines+markers", showlegend=False,
                        line=dict(color=color, width=2, dash="dot"), marker=dict(size=8),
                        error_y=dict(type="data", symmetric=False, array=[h - p for h, p in zip(r["hi"], r["point"])], arrayminus=[p - l for l, p in zip(r["lo"], r["point"])], thickness=1.2, width=0),
                        hovertemplate="%{y:,.0f}")
    fig.update_yaxes(rangemode="tozero")
    show(style(fig, 320), "forecast")
    st.caption(f"About {fc['scenarios']['waiver_stays']['total']:,.0f} orders over 4 weeks with the waiver and {fc['scenarios']['fee_for_everyone']['total']:,.0f} without. "
               "Bars show about 95% ranges from rolling backtests. The fee line is control-group demand scaled to all users, with today's 16 stores.")

# ---------------------------------------------------------------- ask the data
with tabs[4]:
    st.markdown("Ask about orders, GMV, AOV, margin, repeat rate, on-time %, refunds or delivery minutes, by city, store, hour band, week or group. "
                "This is a rule-based query builder, not a language model: it shows its SQL and says so when it does not understand. It covers all orders since launch and ignores the filters above.")
    if "chat" not in st.session_state:
        st.session_state.chat = []
    picked = None
    row = [*st.columns(3), *st.columns(3)]
    for col, q in zip(row, ask.EXAMPLES):
        if col.button(q, use_container_width=True, key=f"ex_{q}"):
            picked = q
    with st.form("ask", clear_on_submit=True, border=False):
        a, b = st.columns([6, 1], vertical_alignment="bottom")
        typed = a.text_input("Your question", placeholder="Night margin by city", max_chars=200)
        if b.form_submit_button("Ask", use_container_width=True) and typed.strip():
            picked = typed.strip()
    if picked:
        st.session_state.chat.insert(0, (picked, ask.answer(database().cursor(), picked)))
        del st.session_state.chat[10:]
    for q, r in st.session_state.chat:
        with st.chat_message("user"):
            st.write(q)
        with st.chat_message("assistant"):
            if "error" in r:
                st.write(r["error"])
            else:
                st.markdown(r["text"])
                if r["dims"]:
                    st.dataframe(pretty(r["table"]), hide_index=True, use_container_width=True)
                with st.expander("SQL used"):
                    st.code(r["sql"], language="sql", wrap_lines=True)

# ---------------------------------------------------------------- definitions
with tabs[5]:
    dq = load("outputs/data_quality.json")
    st.markdown(f"""
- **Orders**: {dq['clean_orders']:,} delivered orders over 16 weeks, cleaned from {dq['raw_rows']:,} raw rows. {dq['launch_orders']:,} of them are since launch.
- **Night**: placed 00:00 to 04:00 IST. Everything else is day.
- **Margin per order**: 22% × (GMV − discount) + delivery fee − rider cost − ₹7 packaging − night store cost.
- **Night store cost**: ₹2,300 per night-enabled store per night, shared across that store's orders that night. One group or hour band alone therefore carries only its share.
- **Repeat rate**: % of customers with two or more orders inside the current selection. Filter to the two night bands to get the night repeat rate.
- **On-time %**: delivered within the promised minutes (15 at night, 10 by day).
- **Refunds** count against the hour of the original order. Margin is before refunds, as the cost sheet defines it.
- **Conversion**: % of assigned users who placed at least one night order. The data has no app sessions.
""")
