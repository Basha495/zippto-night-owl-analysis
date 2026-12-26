"""Zippto Night Owl dashboard. Run: streamlit run dashboard.py

Reads only files committed to the repo (app_data/ and outputs/), so it runs on Streamlit Cloud as is.
"""
import importlib
import json
import textwrap

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ask
from metrics import METRICS, ROOT, build_sql, connect, fmt

importlib.reload(ask)   # Streamlit Cloud keeps the old ask.py in memory after an update

INK, MUTED, GRID, SURFACE, FONT = "#25201e", "#423731", "rgba(74,49,33,.16)", "#f4eadf", "Manrope, sans-serif"
BAND = {"Night": "#00785c", "Day": "#a86a00"}
GROUP = {"free_delivery": "#a83a24", "control": "#5d4a9c"}
GAIN, LOSS = "#00785c", "#a83a24"
GROUP_NAME = {"free_delivery": "Free delivery", "control": "Control (₹25 fee)"}
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
BANDS = ["00-02 Night", "02-04 Night", "06-12 Morning", "12-17 Afternoon", "17-22 Evening", "22-24 Late evening"]
KPIS = ["orders", "gmv", "aov", "margin", "repeat_rate", "on_time"]
NIGHTS, STORE_COST = 56, 2300

st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")
PHONE = "Mobile" in st.context.headers.get("User-Agent", "")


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


def card(name: str):
    """A glass panel. theme.css styles every container whose key starts with card_."""
    return st.container(key=f"card_{name}")


def quote(values) -> str:
    return ", ".join(f"'{v}'" for v in values)


def style(fig, height=300, prefix="", suffix="", legend=True):
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=30 if legend else 8, b=8), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                      font=dict(family=FONT, color=MUTED, size=12), hovermode="x unified", showlegend=legend,
                      hoverlabel=dict(bgcolor="#faf3eb", bordercolor="#dccab9", font=dict(family=FONT, color=INK)),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title=None, font=dict(color=MUTED)), separators=".,")
    fig.update_xaxes(showgrid=False, linecolor=GRID, tickfont=dict(color=MUTED), nticks=5 if PHONE else 12, spikecolor=MUTED, spikethickness=1, title=None)
    fig.update_yaxes(gridcolor=GRID, tickfont=dict(color=MUTED), zeroline=True, zerolinecolor="rgba(74,49,33,.5)", tickprefix=prefix, ticksuffix=suffix, title=None)
    return fig


def show(fig, key):
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False}, key=key)


def download(df: pd.DataFrame, label: str, name: str):
    st.download_button(label, df.to_csv(index=False).encode("utf-8-sig"), f"zippto_{name}.csv", "text/csv", key=f"dl_{name}")


def every_label(fig):
    """Show each bar's label, on two lines and smaller on phones."""
    names = fig.data[0].x
    fig.update_xaxes(tickmode="array", tickvals=list(names), ticktext=[n.replace(" ", "<br>", 1) if PHONE else n for n in names], tickangle=0, tickfont=dict(size=10 if PHONE else 12))


def lines(df, metric, by, colors, names=None, prefix="", suffix=""):
    fig = go.Figure()
    for k, color in colors.items():
        d = df[df[by] == k]
        if len(d):
            fig.add_scatter(x=d.label, y=d[metric], name=(names or {}).get(k, k), mode="lines+markers",
                            line=dict(color=color, width=2), marker=dict(size=8, line=dict(color=SURFACE, width=2)),
                            hovertemplate=prefix + ("%{y:,.0f}" if metric == "orders" else "%{y:,.1f}") + suffix)
    fig.update_xaxes(categoryorder="array", categoryarray=df.label.unique())   # nights start later than days, so the first line cannot set the order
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
st.markdown(f"""<style>{(ROOT / "theme.css").read_text(encoding="utf-8")}</style>
<div class="brand"><i></i><span><b>ZIPPTO</b><small>India AI Open, Round 2</small></span></div>""", unsafe_allow_html=True)
st.title("Zippto Night Owl")
st.markdown("Midnight to 4 AM delivery, launched 28 September 2026. **Nights lost ₹6.3 lakh in 8 weeks. Free delivery is the wrong fix; store density is the right one.**")

label = {w: f"W{w} ({pd.Timestamp('2026-08-03') + pd.Timedelta(weeks=w - 1):%d %b})" for w in range(1, 17)}
f1, f2, f3, f4 = st.container(key="filters").columns([1.2, 1.4, 1.5, 1.2])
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
        for col, m in zip(st.container(key="kpis").columns(6), KPIS):
            value = f"₹{total[m] / 1e7:.2f} cr" if m == "gmv" and total[m] >= 1e7 else fmt(m, total[m])
            col.metric(METRICS[m][0], value)
        split = run(build_sql(KPIS + ["minutes", "refund_rate"], ["band"], where, "band DESC"))
        with card("split"):
            st.dataframe(pretty(split), hide_index=True, use_container_width=True)
            st.caption("Night looks more on time only because night orders are promised in 15 minutes and day orders in 10. Compare the delivery minutes.")

        wk = run(build_sql(["orders", "margin", "aov", "on_time"], ["week", "band"], where)).assign(label=lambda d: d.week.map(lambda w: label[w].replace(" (", "<br>").rstrip(")")))
        a, b = st.columns(2)
        with a, card("orders"):
            st.subheader("Orders per week")
            fig = lines(wk, "orders", "band", BAND)
            fig.update_yaxes(rangemode="tozero")
            show(fig, "w_orders")
        with b, card("margin"):
            st.subheader("Margin per order")
            show(lines(wk, "margin", "band", BAND, prefix="₹"), "w_margin")
        a, b = st.columns(2)
        with a, card("average"):
            st.subheader("Average order value")
            fig = lines(wk, "aov", "band", BAND, prefix="₹")
            fig.update_yaxes(rangemode="tozero")
            show(fig, "w_aov")
        with b, card("on_time"):
            st.subheader("On-time %")
            fig = lines(wk, "on_time", "band", BAND, suffix="%")
            fig.update_yaxes(range=[0, 100])
            show(fig, "w_ontime")
        download(wk.assign(week_starting=wk.week.map(lambda w: f"{pd.Timestamp('2026-08-03') + pd.Timedelta(weeks=w - 1):%Y-%m-%d}")).drop(columns="label"), "Download the weekly numbers (CSV)", "weekly")

        steps = run(f"""SELECT count(*) AS n, avg(0.22 * (gmv - discount)) AS goods, avg(delivery_fee) AS fee, -avg(rider_cost) AS rider, -7.0 AS packaging,
            -avg(store_cost) AS store, avg(margin) AS margin FROM orders WHERE {where} AND band = 'Night'""").iloc[0]
        if steps.n:
            parts = [steps[k] for k in ("goods", "fee", "rider", "packaging", "store")]
            fig = go.Figure(go.Waterfall(x=["22% of goods", "Delivery fee", "Rider", "Packaging", "Night store", "Margin"], y=[*parts, 0], measure=["relative"] * 5 + ["total"],
                                         text=[fmt("margin", v) for v in (*parts, steps.margin)], textposition="outside", cliponaxis=False, hoverinfo="skip",
                                         increasing=dict(marker_color=GAIN), decreasing=dict(marker_color=LOSS), totals=dict(marker_color=INK), connector=dict(line=dict(color=GRID, width=1))))
            style(fig, 320, prefix="₹", legend=False)
            fig.update_layout(margin=dict(l=8, r=8, t=26, b=8))
            fig.update_traces(textfont=dict(color=INK))
            every_label(fig)
            with card("steps"):
                st.subheader("How one night order makes or loses money")
                show(fig, "steps")
                st.caption("Average per night order for the filters above. The store costs ₹2,300 a night however many orders come in, so its share falls as orders rise.")

        hb = run(build_sql(["margin"], ["hour_band", "city"], where)).pivot(index="hour_band", columns="city", values="margin")
        hb = hb[[c for c in CITIES if c in hb]]
        hb["All shown"] = run(build_sql(["margin"], ["hour_band"], where)).set_index("hour_band").margin
        hb.index.name = "Hour band"
        with card("hour_bands"):
            st.subheader("Margin per order by hour band and city")
            st.dataframe(hb.style.format(lambda v: fmt("margin", v)).map(lambda v: f"color: {LOSS}; font-weight: 600" if v < 0 else ""),
                         use_container_width=True)

# ---------------------------------------------------------------- drill-down
with tabs[1]:
    pick = card("pick")
    pick.markdown("Pick a city, then a store, then a week, down to single orders. The filters above still apply.")
    a, b, c = pick.columns(3)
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
        fig = go.Figure(go.Bar(x=t[level], y=t.margin, marker=dict(color=BAND["Night"], cornerradius=4), width=min(.5, .022 * len(t)),
                               hovertemplate="₹%{y:,.2f}<extra></extra>"))
        with card("drill"):
            st.subheader(f"Margin per order by {level}")
            show(style(fig, 260, prefix="₹", legend=False), "drill")
            st.dataframe(pretty(t), hide_index=True, use_container_width=True)
        if d_store != "All":
            detail = run(f"""SELECT order_no, strftime(ts_ist, '%d %b %H:%M') AS placed_ist, hour_band, experiment_group, gmv, discount, delivery_fee,
                promo_code, refund_gmv, promised_minutes, delivered_minutes, rider_cost, round(store_cost, 2) AS store_cost, round(margin, 2) AS margin
                FROM orders WHERE {dw} ORDER BY ts_ist LIMIT 2000""")
            with card("detail"):
                st.subheader("Orders")
                st.dataframe(detail, hide_index=True, use_container_width=True, height=320)
                st.caption(f"{len(detail):,} orders shown (limit 2,000).")
                download(detail, "Download these orders (CSV)", "orders")

# ---------------------------------------------------------------- experiment
with tabs[2]:
    e = load("outputs/experiment.json")
    night = e["effects"]["night_orders"]
    st.subheader("Free delivery buys more orders, but the lift fades and never covers its cost")
    a, b, c, d = st.container(key="lifts").columns(4)
    a.metric("Lift in night orders per user", f"+{night['lift']:.1f}%", help=f"95% CI {night['lift_lo']:.1f}% to {night['lift_hi']:.1f}%")
    b.metric("Lift in the last 2 weeks", f"+{e['novelty']['last2']['lift']:.1f}%", help="95% CI includes zero")
    c.metric("Lift needed to break even", f"+{e['breakeven_lift_pct']:.0f}%")
    d.metric("Cost of the waiver, 8 weeks", f"₹{e['waiver_cost_8w'] / 1e5:.2f} lakh")

    wkly = load("outputs/experiment_weekly.csv")
    x = [f"Week {w}" for w in wkly.launch_week]
    fig = go.Figure(go.Scatter(x=x, y=wkly.lift, mode="lines+markers", name="Lift", line=dict(color=GROUP["free_delivery"], width=2), marker=dict(size=9, line=dict(color=SURFACE, width=2)),
                               fill="tozeroy", fillgradient=dict(type="vertical", colorscale=[[0, "rgba(168,58,36,.02)"], [1, "rgba(168,58,36,.2)"]]),
                               error_y=dict(type="data", symmetric=False, array=wkly.lift_hi - wkly.lift, arrayminus=wkly.lift - wkly.lift_lo, color="#8d7b6e", thickness=1.5, width=0),
                               hovertemplate="%{y:.1f}%"))
    fig.add_hline(y=e["breakeven_lift_pct"], line=dict(color=MUTED, dash="6px,4px", width=1.5),
                  annotation_text=f"Needed to pay for the waiver: {e['breakeven_lift_pct']:.0f}%", annotation_position="top right")
    with card("novelty"):
        st.markdown("**Lift in night orders per user, by launch week** (bars show 95% confidence intervals, all cities)")
        show(style(fig, 320, suffix="%", legend=False), "novelty")

    places = pd.DataFrame(e["by_city"]).T.loc[CITIES[::-1]]
    fig = go.Figure(go.Scatter(x=places.lift, y=places.index, mode="markers", marker=dict(size=11, color=GROUP["free_delivery"]), hovertemplate="%{x:.1f}%<extra></extra>",
                               error_x=dict(type="data", symmetric=False, array=places.lift_hi - places.lift, arrayminus=places.lift - places.lift_lo, color="#8d7b6e", thickness=1.5, width=0)))
    style(fig, 230, legend=False)
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(range=[-5, 72], ticksuffix="%", showgrid=True, gridcolor=GRID, zeroline=True, zerolinecolor="rgba(74,49,33,.5)")
    fig.update_yaxes(automargin=True, showgrid=False, zeroline=False)
    fig.add_vline(x=e["breakeven_lift_pct"], line=dict(color=MUTED, dash="6px,4px", width=1.5))
    with card("lift_city"):
        st.markdown("**Lift by city, all 8 weeks** (bars show 95% confidence intervals)")
        show(fig, "lift_city")
        st.caption(f"No city comes near the {e['breakeven_lift_pct']:.0f}% needed (dashed line). The intervals overlap, so do not read much into the differences between cities.")

    users = load("app_data/assigned_users.csv")
    users = users[users.city.isin(city or CITIES)].groupby("experiment_group").assigned_users.sum()
    w = f"band = 'Night' AND week BETWEEN {week[0]} AND {week[1]}" + (f" AND city IN ({quote(city)})" if city else "")
    g = run(f"""SELECT experiment_group, count(*) AS n, count(DISTINCT customer_no) AS buyers, avg(gmv) AS aov, avg(margin + store_cost) AS before_store,
        avg(margin) AS margin FROM orders WHERE {w} GROUP BY 1 ORDER BY 1 DESC""").set_index("experiment_group")
    with card("groups"):
        st.markdown("**Night orders by group for the cities and weeks selected above**")
        if len(g):
            st.dataframe(pd.DataFrame({"Group": [GROUP_NAME[i] for i in g.index], "Assigned users": users[g.index].values,
                                       "Night orders": g.n.values, "Night orders per user": (g.n / users[g.index]).round(4).values,
                                       "Conversion %": (100 * g.buyers / users[g.index]).round(2).values, "Orders per buyer": (g.n / g.buyers).round(2).values,
                                       "Night AOV (₹)": g.aov.round(2).values, "Margin before store cost (₹)": g.before_store.round(2).values,
                                       "Margin per order (₹)": g.margin.round(2).values}), hide_index=True, use_container_width=True)
    with card("readout"):
        st.markdown("**Full readout, per assigned user, all cities and weeks**")
        st.dataframe(pd.DataFrame([{"Metric": v["label"], "Free delivery": round(v["free"], 4), "Control": round(v["control"], 4), "Difference": round(v["diff"], 4),
                                    "95% CI": f"{v['lo']:.4f} to {v['hi']:.4f}", "p (Holm-adjusted)": "<0.001" if v["p_holm"] < .001 else f"{v['p_holm']:.3f}"}
                                   for v in e["effects"].values()]), hide_index=True, use_container_width=True)
        st.caption(f"The split is sound: group sizes p = {e['checks']['srm_p']:.2f}, city mix p = {e['checks']['city_mix_p']:.2f}, pre-launch orders p = {e['checks']['pre_orders']['p']:.2f}.")

# ---------------------------------------------------------------- decision
with tabs[3]:
    s, fc = load("outputs/scenarios.json"), load("outputs/forecast.json")
    plans = pd.DataFrame(s["plans"]).T.iloc[::-1]
    names = ["<br>".join(textwrap.wrap(p, 31)) for p in plans.index]
    worth = [f"₹{v / 1e5:+.1f} lakh".replace("₹-", "−₹").replace("₹+", "₹") for v in plans.pnl]
    fig = go.Figure(go.Bar(y=names, x=plans.pnl / 1e5, orientation="h", width=0.45, customdata=worth, hovertemplate="%{customdata}<extra></extra>",
                           marker=dict(color=[GAIN if v >= 0 else LOSS for v in plans.pnl], cornerradius=4)))
    fig.add_scatter(y=names, x=plans.pnl.clip(lower=0) / 1e5, mode="text", text=["\u00a0\u00a0" + w for w in worth], textposition="middle right", textfont=dict(color=INK, weight=700), cliponaxis=False, hoverinfo="skip")
    style(fig, 330, legend=False)
    fig.update_layout(hovermode="closest", margin=dict(l=8, r=48, t=8, b=8))
    fig.update_xaxes(range=[-7, 3], showticklabels=False, showline=False, zeroline=True, zerolinecolor="rgba(74,49,33,.5)")
    fig.update_yaxes(automargin=True, showgrid=False)
    with card("plans"):
        st.subheader("What each plan would have earned over the 8 weeks")
        show(fig, "plans")
        st.caption("Plans with the fee assume everyone behaves like the control group. That is what the experiment measured. How many orders survive a store closure has not been measured, so test it below.")

    with card("try"):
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
    st.container(key="total").metric("Total, all cities, ₹25 fee for everyone", fmt("pnl", sum(result)))

    size = load("outputs/margin_by_order_size.csv")
    fig = go.Figure(go.Bar(x=size.order_size, y=size.margin_before_store, width=.5, marker=dict(color=[GAIN if v >= 0 else LOSS for v in size.margin_before_store], cornerradius=4),
                           text=[fmt("margin", v) for v in size.margin_before_store], textposition="outside", textfont=dict(color=INK), cliponaxis=False, customdata=size.share_of_orders,
                           hovertemplate="%{customdata:.0f}% of orders<extra></extra>"))
    style(fig, 300, prefix="₹", legend=False)
    fig.update_layout(hovermode="closest", margin=dict(l=8, r=8, t=26, b=8))
    every_label(fig)
    small = size.head(2)[["share_of_orders", "share_of_margin"]].sum()
    with card("order_size"):
        st.subheader("Small night orders earn almost nothing")
        show(fig, "order_size")
        st.caption(f"Margin per order before store cost, by order value, for night orders that paid the ₹25 fee. Orders under ₹300 are {small.share_of_orders:.0f}% of these orders but only "
                   f"{small.share_of_margin:.0f}% of this margin. How customers would react to a minimum order value has not been tested.")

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
    with card("forecast"):
        st.subheader("Night orders: next 4 weeks")
        show(style(fig, 320), "forecast")
        st.caption(f"About {fc['scenarios']['waiver_stays']['total']:,.0f} orders over 4 weeks with the waiver and {fc['scenarios']['fee_for_everyone']['total']:,.0f} without. "
                   "Bars show about 95% ranges from rolling backtests. The fee line is control-group demand scaled to all users, with today's 16 stores.")

# ---------------------------------------------------------------- ask the data
with tabs[4]:
    with card("ask"):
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
    if st.session_state.chat:
        with card("chat"):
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
    with card("cleaning"):
        st.subheader("From raw rows to clean orders")
        left, steps = dq["raw_rows"], [("Raw rows", "As downloaded", 0)]
        steps += [("Time zones", f"{dq['utc_rows']:,} rows in UTC moved to IST", 0), ("City names", f"{dq['city_spellings']} spellings mapped to 4 cities ({dq['city_rows_changed']:,} rows)", 0),
                  ("Duplicates", "One row kept per order", dq["dup_rows"]), ("Test orders", "Dropped", dq["test_rows"]), ("Cancelled orders", "Dropped: never delivered", dq["cancelled_rows"]),
                  ("Refund rows", "Moved onto the original order", dq["refund_rows"])]
        table = []
        for name, what, drop in steps:
            left -= drop
            table.append({"Step": name, "What was done": what, "Rows removed": f"{drop:,}", "Rows left": f"{left:,}"})
        st.dataframe(pd.DataFrame(table), hide_index=True, use_container_width=True)
    card("definitions").markdown(f"""
- **Orders**: {dq['clean_orders']:,} delivered orders over 16 weeks, cleaned from {dq['raw_rows']:,} raw rows. {dq['launch_orders']:,} of them are since launch.
- **Night**: placed 00:00 to 04:00 IST. Everything else is day.
- **Margin per order**: 22% × (GMV − discount) + delivery fee − rider cost − ₹7 packaging − night store cost.
- **Night store cost**: ₹2,300 per night-enabled store per night, shared across that store's orders that night. One group or hour band alone therefore carries only its share.
- **Repeat rate**: % of customers with two or more orders inside the current selection. Filter to the two night bands to get the night repeat rate.
- **On-time %**: delivered within the promised minutes (15 at night, 10 by day).
- **Refunds** count against the hour of the original order. Margin is before refunds, as the cost sheet defines it.
- **Conversion**: % of assigned users who placed at least one night order. The data has no app sessions.
""")

st.caption("Background photo by [GoodLifeConstruction](https://unsplash.com/photos/e0oJLc5FYsg) on Unsplash.")
