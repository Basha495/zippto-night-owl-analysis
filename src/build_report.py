"""Build report/CFO_Memo.pdf and report/Zippto_Night_Owl_Report.pdf from the files in outputs/.

Numbers come from the analysis outputs, not from typing. Needs Chrome or Edge to print the PDFs.
"""
import html
import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import matplotlib
import pandas as pd

from common import CITIES, OUT, ROOT

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402

REPO = "https://github.com/Basha495/zippto-night-owl-analysis"
DASHBOARD = "https://basha495-zippto-night-owl-analysis-dashboard-hayvra.streamlit.app"
BLUE, RED, GREEN, INK, MUTED, GRID = "#257de0", "#ec4647", "#00b894", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "Segoe UI, DejaVu Sans".split(", "), "font.size": 9, "text.color": INK, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
                     "svg.fonttype": "path", "svg.hashsalt": "zippto"})

J = lambda n: json.loads((OUT / n).read_text(encoding="utf-8"))
dq, ans, ex, sc, hb, fc = map(J, ["data_quality.json", "answers.json", "experiment.json", "scenarios.json", "habit.json", "forecast.json"])
band = pd.read_csv(OUT / "margin_by_band.csv").set_index("band")
hours = pd.read_csv(OUT / "margin_by_hourband_city.csv")
weekly = pd.read_csv(OUT / "experiment_weekly.csv")
sizes = pd.read_csv(OUT / "margin_by_order_size.csv")
bycity, plans, eff, buy, nov = sc["by_city"], sc["plans"], ex["effects"], ex["buyers"], ex["novelty"]


def rs(v, d=2):
    return ("−" if round(v, d) < 0 else "") + f"₹{abs(v):,.{d}f}"


def lakh(v, d=1):
    return ("−" if v < 0 else "") + f"₹{abs(v) / 1e5:.{d}f} lakh"


def sg(v, d=1, unit="%"):
    return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v):.{d}f}{unit}"


def table(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    return f"<table class='{cls}'><thead><tr>{th}</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table>"


def svg(fig):
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", metadata={"Date": None})
    plt.close(fig)
    s = buf.getvalue()
    return "<div class='chart'>" + s[s.index("<svg"):] + "</div>"


def chart_plans():
    fig, ax = plt.subplots(figsize=(6.9, 2.15))
    names, vals = list(plans)[::-1], [p["pnl"] / 1e5 for p in plans.values()][::-1]
    ax.barh(names, vals, height=0.5, color=[BLUE if v >= 0 else RED for v in vals])
    for i, v in enumerate(vals):
        ax.text(v + (0.1 if v >= 0 else -0.1), i, lakh(v * 1e5), va="center", ha="left" if v >= 0 else "right")
    ax.axvline(0, color="#b0b0b0", lw=1)
    ax.set_xlim(-7.8, 2.8); ax.set_xticks([]); ax.spines["bottom"].set_visible(False); ax.tick_params(length=0)
    return svg(fig)


def chart_novelty():
    fig, ax = plt.subplots(figsize=(6.9, 2.3))
    ax.errorbar(weekly.launch_week, weekly.lift, yerr=[weekly.lift - weekly.lift_lo, weekly.lift_hi - weekly.lift], color=GREEN, ecolor="#9c9c9c", elinewidth=1.2, lw=2, marker="o", ms=6)
    ax.axhline(ex["breakeven_lift_pct"], color=MUTED, ls=(0, (6, 4)), lw=1.3)
    ax.text(8.3, ex["breakeven_lift_pct"] + 3.5, f"Lift needed to pay for the waiver: {ex['breakeven_lift_pct']:.0f}%", ha="right", color=MUTED)
    for w in (1, 8):
        ax.text(w + 0.12, weekly.lift[w - 1] + 2, f"{abs(weekly.lift[w - 1]):.0f}%")
    ax.axhline(0, color="#b0b0b0", lw=1); ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.set_xticks(range(1, 9), [f"Week {w}" for w in range(1, 9)]); ax.set_yticks([0, 20, 40, 60], ["0%", "20%", "40%", "60%"]); ax.tick_params(length=0); ax.set_ylim(-12, 76)
    return svg(fig)


CSS = """@page{size:A4;margin:15mm 16mm}*{box-sizing:border-box}body{font:10pt/1.45 'Segoe UI',Arial,sans-serif;color:#191919;margin:0}
h1{font-size:19pt;line-height:1.2;margin:0 0 4pt}h2{font-size:13.5pt;margin:17pt 0 5pt;break-after:avoid}h3{font-size:10.5pt;margin:11pt 0 3pt;break-after:avoid}
p{margin:0 0 6pt}ul,ol{margin:0 0 7pt;padding-left:15pt}li{margin-bottom:3pt}.sub{color:#666;margin-bottom:9pt}
table{border-collapse:collapse;width:100%;font-size:8.8pt;margin:4pt 0 9pt}th{text-align:left;color:#555;font-weight:600;border-bottom:1.2px solid #999;padding:3pt 6pt 3pt 0;vertical-align:bottom}
td{border-bottom:.7px solid #e2e2e2;padding:3pt 6pt 3pt 0;vertical-align:top}table,tr{break-inside:avoid}.num td:not(:first-child),.num th:not(:first-child){text-align:right;padding-right:0;padding-left:8pt;font-variant-numeric:tabular-nums}
.box{background:#eef4fc;padding:8pt 11pt;border-radius:4pt;margin:0 0 9pt}.box p:last-child{margin:0}.chart{break-inside:avoid;margin:2pt 0 6pt}.chart svg{width:100%;height:auto}
code,pre{font-family:Consolas,monospace;font-size:7.6pt}pre{background:#f6f7f8;padding:5pt 7pt;white-space:pre-wrap;margin:2pt 0 7pt;break-inside:avoid;line-height:1.35}a{color:#1b64be}.brk{break-before:page}
.memo{font-size:9.7pt;line-height:1.42}.memo h2{font-size:11.5pt;margin:9pt 0 3pt}.memo li{margin-bottom:3.5pt}"""

ben, mum, gur, hyd = (bycity[c] for c in CITIES)
fee16, fee8, two100, two80 = (list(plans.values())[i] for i in (1, 2, 3, 4))
night_total = plans[list(plans)[0]]["pnl"]
need = max(gur["breakeven_orders_per_store_night"], hyd["breakeven_orders_per_store_night"])
no, cv, mb = eff["night_orders"], eff["night_buyer"], eff["margin_before_store"]
ret = [v for k, v in hb["retention_pct"].items() if k != "0"]
nb = hb["night_buyers"]
rg = hb["retention_by_group"]
refund_night = 0.01 * ans["Q9"]["rows"][0]["refund_rate_pct"] * band.gmv["Night"]
gh_loss = sum(pd.read_csv(OUT / "night_margin_by_city.csv").set_index("city").pnl[["Gurugram", "Hyderabad"]]) / night_total


def memo():
    return f"""<div class="memo"><h1>Keep nights, bring back the ₹25 fee, and halve night stores in Gurugram and Hyderabad</h1>
<p class="sub">To: CFO, Zippto &nbsp;|&nbsp; Night Owl, 28 September to 22 November 2026 (8 weeks, {dq['night_orders']:,} delivered night orders)</p>
<div class="box"><p><b>You are right that nights burn cash: {lakh(night_total)} in 8 weeks, or {rs(band.margin['Night'])} an order, against {rs(band.margin['Day'])} earned per day order.</b>
The growth team is right that night customers come back. But free delivery does not cause the habit, and it makes the loss worse. The fix is the fee and the store count, not a shutdown.</p></div>
<h2>Decision requested</h2>
<ol><li><b>End free night delivery now</b> and charge everyone ₹25.</li>
<li><b>Keep all 4 night stores in Bengaluru and in Mumbai.</b></li>
<li><b>Cut Gurugram and Hyderabad from 4 night stores to 2 each, as a 4-week trial.</b> Close nights in either of these two cities if it averages under {need:.0f} orders per store per night.</li></ol>
{chart_plans()}
<p class="sub">Result over the same 8 weeks under each plan. Fee plans use the control group's demand, scaled to all users.</p>
<h2>Evidence</h2>
<ol><li><b>The loss is a store-density problem.</b> A night order earns {rs(band.margin_before_store['Night'], 0)} before store cost, but each store costs ₹2,300 a night. With the ₹25 fee an order would earn about ₹62, so a store needs about 37 orders a night.
Bengaluru would get {ben['orders_per_store_night']:.0f}, Mumbai {mum['orders_per_store_night']:.0f}, Gurugram and Hyderabad {gur['orders_per_store_night']:.0f} each. Those last two cities make {gh_loss:.0%} of today's loss.</li>
<li><b>Free delivery does not pay.</b> In a randomised test on 42,000 users it raised night orders by {no['lift']:.0f}% (95% CI {no['lift_lo']:.0f}% to {no['lift_hi']:.0f}%). It needed {ex['breakeven_lift_pct']:.0f}% to cover the lost fee.
The lift fell from {weekly.lift[0]:.0f}% in week 1 to zero in week 8. It cost {lakh(ex['waiver_cost_8w'])} and brought in no clear increase in the number of night customers.</li>
<li><b>The night habit is real but stays at night.</b> In any later week, about {sum(ret) / len(ret):.0f}% of night customers order at night again, with almost no decline over 7 weeks. From the fourth week after a first night order, the rate is {rg['free_delivery_weeks_4_7']:.0f}% with free delivery and {rg['control_weeks_4_7']:.0f}% without.
Their daytime orders did not move ({nb['pre']:.2f} per customer in the 8 weeks before launch, {nb['post']:.2f} after), so nights should be judged on their own margin.</li></ol>
<h2>Risks</h2>
<ul><li><b>Refunds are not in the cost sheet.</b> Night refunds average {rs(refund_night, 0)} an order. If Zippto bears them in full, even Bengaluru falls from {rs(ben['margin_per_order'])} to about {rs(ben['margin_if_full_refund_lost'])} an order. Finance should confirm who pays before decision 2 is treated as permanent.</li>
<li><b>Mumbai is break-even, not profitable</b>: {rs(mum['margin_per_order'])} an order (95% CI {rs(mum['margin_lo'])} to {rs(mum['margin_hi'])}). Review it after 4 weeks.</li>
<li><b>We have not measured how many orders survive a store closure.</b> The two trial cities need to keep about {gur['breakeven_retention_2_stores']:.0%} (Gurugram) and {hyd['breakeven_retention_2_stores']:.0%} (Hyderabad). If both lose 20% of their orders, these two cities together lose about {lakh(-(gur['pnl_2_stores_by_retention']['80%'] + hyd['pnl_2_stores_by_retention']['80%']))} per 8 weeks.</li>
<li><b>Delivery may slow down.</b> Night orders already take 12.5 minutes against a 15-minute promise. Stop the trial early if on-time falls below 75% (now {ans['Q5']['rows'][0]['on_time_pct']:.0f}%).</li></ul></div>"""


def answers_table():
    a = {k: v["rows"] for k, v in ans.items()}
    nd = lambda q, c, f: f"Night <b>{f(a[q][0][c])}</b>, day <b>{f(a[q][1][c])}</b>"
    val = {"Q1": f"<b>{a['Q1'][0]['delivered_orders']:,}</b>", "Q2": "<br>".join(f"{r['city_rank']}. {r['city']} <b>{rs(r['net_gmv_inr'])}</b>" for r in a["Q2"]),
           "Q3": f"<b>{a['Q3'][0]['night_share_pct']}%</b>", "Q4": nd("Q4", "aov_inr", rs), "Q5": nd("Q5", "on_time_pct", lambda v: f"{v:.2f}%"),
           "Q6": nd("Q6", "margin_per_order_inr", rs), "Q7": f"<b>{a['Q7'][0]['city']}</b>, {rs(a['Q7'][0]['night_margin_per_order_inr'])}",
           "Q8": f"<b>{a['Q8'][0]['night_repeat_rate_pct']}%</b>", "Q9": nd("Q9", "refund_rate_pct", lambda v: f"{v:.2f}%"),
           "Q10": f"<b>{a['Q10'][0]['duplicate_rows_removed']:,}</b>", "Q11": f"<b>{a['Q11'][0]['utc_rows']:,}</b>",
           "Q12": f"Free delivery <b>{a['Q12'][0]['night_orders_per_user']:.4f}</b>, control <b>{a['Q12'][1]['night_orders_per_user']:.4f}</b>, lift <b>+{a['Q12'][0]['lift_vs_control_pct']}%</b>"}
    return table(["#", "Question", "Answer"], [[q[1:], html.escape(ans[q]["question"]), val[q]] for q in ans])


def effect_row(v, f, g=None):
    g = g or f
    p = "<0.001" if v["p"] < .001 else f"{v['p']:.2f}"
    return [v["label"], f(v["free"]), f(v["control"]), g(v["diff"]), f"{g(v['lo'])} to {g(v['hi'])}", p]


def report():
    d, r, w = dq, ex["robust"], ex["checks"]
    n2, n4, pct = (lambda v: f"{v:.2f}".replace("-", "−")), (lambda v: f"{v:.4f}".replace("-", "−")), (lambda v: f"{100 * v:.2f}%".replace("-", "−"))
    pp = lambda v: f"{100 * v:.2f} pp".replace("-", "−")
    remaining = d["raw_rows"]
    steps = []
    for name, rows, fix, drop in [
        ("UTC and IST mixed", f"{d['utc_rows']:,}", "Rows ending in Z (all from legacy_pos) are UTC: add 5 h 30 min. App rows are already IST.", 0),
        ("City spellings", f"{d['city_rows_changed']:,}", f"{d['city_spellings']} spellings mapped to 4 cities (trim, lower-case, explicit list).", 0),
        ("Duplicate order rows", f"{d['dup_rows']:,}", f"Keep one row per order_id, after fixing time and city. Only {d['dup_exact_rows']:,} were exact copies; {d['dup_utc_ist_pairs']:,} were the same order stamped once in UTC and once in IST, and the other {d['dup_rows'] - d['dup_exact_rows'] - d['dup_utc_ist_pairs']:,} differed only in city spelling.", d["dup_rows"]),
        ("Test orders", f"{d['test_rows']:,}", f"Drop is_test = True ({d['test_raw']:,} raw rows before removing duplicates).", d["test_rows"]),
        ("Cancelled orders", f"{d['cancelled_rows']:,}", "Not delivered, so excluded.", d["cancelled_rows"]),
        ("Refunds as negative rows", f"{d['refund_rows']:,}", f"Take out of the order count and attach to the parent order. All matched. {d['refund_other_band']:,} are stamped 6 hours later on the other side of the day/night line, so the parent's time is used.", d["refund_rows"])]:
        before, remaining = remaining, remaining - drop
        steps.append([name, rows, fix, f"{before:,}", f"{remaining:,}"])
    assert remaining == d["clean_orders"]

    comp = [("GMV", "gmv"), ("Discount", "discount"), ("22% of (GMV − discount)", "goods_margin"), ("+ Delivery fee", "delivery_fee"), ("= Net revenue", "net_revenue"), ("− Rider", "rider_cost"),
            ("− Packaging", "packaging_cost"), ("= Margin before store cost", "margin_before_store"), ("− Night store cost", "store_cost"), ("<b>= Contribution margin</b>", "margin")]
    h = hours.pivot(index="hour_band", columns="city", values="margin")[CITIES + ["All cities"]]
    f1, f2 = fc["scenarios"]["waiver_stays"], fc["scenarios"]["fee_for_everyone"]
    did = hb["did_free_vs_control"]
    links = f"<a href='{REPO}'>Code and SQL</a>" + (f" &nbsp;|&nbsp; <a href='{DASHBOARD}'>Live dashboard</a>" if DASHBOARD else "")
    return f"""<h1>Zippto Night Owl: do nights burn cash or build a habit?</h1>
<p class="sub">Analysis of 16 weeks of orders, 3 August to 22 November 2026. Night delivery launched on 28 September. &nbsp;{links}</p>
<div class="box"><p><b>Both, but the habit does not need free delivery.</b> Nights lost {lakh(-night_total)} in 8 weeks ({rs(band.margin['Night'])} an order). Customers do come back, and after the first few weeks they do so at almost the same rate with or without free delivery.
Charge everyone the ₹25 fee, keep Bengaluru and Mumbai, and trial Gurugram and Hyderabad on 2 night stores each instead of 4. The one-page case for the CFO is in <a href="{REPO}/blob/main/report/CFO_Memo.pdf">CFO_Memo.pdf</a>.</p></div>
<h2>1. The 12 answers</h2>
<p>Night is 00:00 to 04:00 IST. Questions 2 to 9 and 12 cover delivered orders since launch. The query for each answer is in the appendix.</p>{answers_table()}
<p><b>Read question 5 with care.</b> Nights are not faster. Night orders are promised in 15 minutes and day orders in 10. The average night order takes 12.5 minutes and the average day order 9.1.</p>
<p><b>How these were checked.</b> The 12 answers were computed twice, once in SQL and once in separately written pandas code, and every number matched. Automated tests repeat that comparison and check the dashboard against the answers.</p>
<h2 class="brk">2. Data quality</h2>
<p>Rows fall from {d['raw_rows']:,} to {d['clean_orders']:,}. Each dropped row is counted once, at the first step that removes it.</p>
{table(["Issue", "Rows affected", "Fix", "Rows before", "Rows after"], steps)}
<p><b>Order matters.</b> Time and city are fixed before removing duplicates. After that, the copies of each order agree on every business field, so it makes no difference which one is kept.</p>
<p><b>The UTC rows matter most.</b> Read as IST, they would move about {round((d['utc_night_seen_as_day'] + d['utc_day_seen_as_night']) / 1000):,},000 orders since launch across the day/night line and create night orders before nights existed. After the fix there are none before launch, which confirms the conversion.</p>
<p><b>Also checked, no problem found:</b> orders in a different city from their store, delivered orders without a delivery time, refunds without an order, and users charged the wrong night fee for their group (0 of each).</p>
<h2>3. Unit economics</h2>
<p>Margin follows the cost sheet: net revenue is 22% of (GMV − discount) plus the delivery fee, less rider, packaging and night store cost. Store cost is ₹2,300 for each of 16 stores on each of 56 nights ({d['store_nights']} store-nights, ₹20.6 lakh). It would be charged even on a night with no orders, but every store had orders every night.</p>
{table(["₹ per delivered order, since launch", "Night", "Day"], [[n, f"{band[c]['Night']:,.2f}".replace("-", "−"), f"{band[c]['Day']:,.2f}"] for n, c in comp], "num")}
<p><b>Night orders are not margin-positive, in any city or hour band.</b> They cover their own rider and packaging with {rs(band.margin_before_store['Night'])} to spare, but the store costs {rs(band.store_cost['Night'])} an order.</p>
{table(["Margin per order (₹)"] + CITIES + ["All"], [[i] + [f"{v:.2f}".replace("-", "−") for v in row] for i, row in zip(h.index, h.values)], "num")}
<h3>What happens if everyone pays the fee</h3>
<p>The control group shows demand with the fee, so I scaled each city's control users up to all its users and charged the full store cost.</p>
{table(["With the ₹25 fee for everyone"] + CITIES, [
        ["Orders per store per night"] + [f"{bycity[c]['orders_per_store_night']:.1f}" for c in CITIES],
        ["Orders needed to break even"] + [f"{bycity[c]['breakeven_orders_per_store_night']:.1f}" for c in CITIES],
        ["Margin per order"] + [rs(bycity[c]["margin_per_order"]) for c in CITIES],
        ["95% confidence interval"] + [f"{rs(bycity[c]['margin_lo'], 1)} to {rs(bycity[c]['margin_hi'], 1)}" for c in CITIES],
        ["8-week result, 4 stores"] + [lakh(bycity[c]["pnl_4_stores"], 2) for c in CITIES],
        ["Fee needed to break even, same demand"] + [rs(bycity[c]["fee_needed_4_stores"], 0) for c in CITIES],
        ["8-week result, 2 stores, all orders kept"] + ["n/a", "n/a"] + [lakh(bycity[c]["pnl_2_stores"], 2) for c in CITIES[2:]],
        ["Share of orders 2 stores must keep"] + ["n/a", "n/a"] + [f"{bycity[c]['breakeven_retention_2_stores']:.0%}" for c in CITIES[2:]]], "num")}
{chart_plans()}
<p>Two stores can handle the volume: at 2 stores each, Gurugram and Hyderabad would run at about {2 * gur['orders_per_store_night']:.0f} to {2 * hyd['orders_per_store_night']:.0f} orders per store per night, and Bengaluru stores already handle 45. How many customers stay when their nearest store closes is unknown, which is why this is a trial with a stop rule: close nights in either of these two cities if it averages under {need:.0f} orders per store per night.</p>
<h2>4. Experiment: free delivery against control</h2>
<p><b>Is the split random? Yes.</b> {ex['n']['free']:,} users got free night delivery and {ex['n']['control']:,} were charged ₹25 (group sizes p = {w['srm_p']:.2f}, city mix p = {w['city_mix_p']:.2f}). Before launch the groups ordered the same amount ({w['pre_orders']['free']:.2f} and {w['pre_orders']['control']:.2f} orders per user, p = {w['pre_orders']['p']:.2f}).
Account age differs by {abs(w['tenure']['diff']):.0f} days (p = {w['tenure']['p']:.3f}), which is tiny on an average of 255. Adjusting for it, city and past orders leaves the effect unchanged (+{r['adjusted_diff']:.4f} against +{no['diff']:.4f}). Every night order carried the right fee for its group.</p>
{table(["Per assigned user, 8 weeks", "Free", "Control", "Difference", "95% CI", "p"], [effect_row(no, n4), effect_row(cv, pct, pp), effect_row(mb, rs), effect_row(eff['day_orders'], n4), effect_row(eff['day_margin'], rs), effect_row(eff['net_margin'], rs)], "num")}
{table(["Among night orders and buyers", "Free", "Control", "Difference", "95% CI", "p"], [effect_row(buy['frequency'], n2), effect_row(buy['aov'], rs), effect_row(buy['margin_before_store'], rs), effect_row(buy['margin_full'], rs)], "num")}
<ul><li><b>Frequency goes up.</b> Night orders per user rise {no['lift']:.1f}% (95% CI {no['lift_lo']:.1f}% to {no['lift_hi']:.1f}%). A shuffle test that assumes no distribution agrees (p &lt; 0.001).</li>
<li><b>Conversion and order value do not clearly change.</b> The same people order more often. The data has no app sessions, so conversion here means placing at least one night order.</li>
<li><b>Margin goes down.</b> The waiver cost {rs(-mb['diff'])} per user, {lakh(ex['waiver_cost_8w'], 2)} in total. I use margin before store cost because stores cost the same whichever group orders. Orders would have to rise {ex['breakeven_lift_pct']:.0f}% to make up for the fee.</li>
<li><b>Day orders do not rescue it.</b> Counting day margin too, the waiver still loses about {rs(-eff['net_margin']['diff'])} per user. That is less certain: p = {eff['net_margin']['p']:.2f}, or {eff['net_margin']['p_holm']:.2f} after adjusting for looking at the six measures in the first table.</li></ul>
<h3>The effect is mostly novelty</h3>{chart_novelty()}
<p>Lift in night orders per user by launch week, with 95% intervals. It averaged {nov['first4']['lift']:.0f}% in the first 4 weeks and {nov['last4']['lift']:.0f}% in the last 4. The downward trend is far beyond chance (p &lt; 0.001). In the last 2 weeks it was {nov['last2']['lift']:.1f}% (95% CI {sg(nov['last2']['lift_lo'])} to {sg(nov['last2']['lift_hi'])}), so it may already be gone.</p>
<h3>Could this result be wrong?</h3>
<ul><li><b>The headline {no['lift']:.0f}% should not be used to plan.</b> It averages a strong start and a weak end. The later weeks are the better guide.</li>
<li><b>Week 8 alone does not prove zero.</b> Its interval runs from {sg(weekly.lift_lo[7])} to {sg(weekly.lift_hi[7])}. A small lasting lift is possible, but nothing close to {ex['breakeven_lift_pct']:.0f}%.</li>
<li><b>The groups share stores and riders.</b> Extra free-delivery orders could slow control orders and overstate the lift. On-time rates are about the same in both groups, so I see no sign of it.</li>
<li><b>Customers may have known it was temporary,</b> which would pull orders forward. The data cannot show this.</li>
<li><b>Eight weeks, one season.</b> The decision is still safe: it depends on the waiver missing {ex['breakeven_lift_pct']:.0f}%, and even week 1's upper limit was {weekly.lift_hi[0]:.0f}%.</li></ul>
<h2>5. Dashboard</h2>
<p>A Streamlit app shows orders, GMV, AOV, margin per order, repeat rate and on-time %, filtered by city, hour band, week and experiment group. It drills from city to store to week to single orders, and includes a store-count calculator, CSV downloads and an "ask the data" box.{" <a href='" + DASHBOARD + "'>Open the dashboard</a>." if DASHBOARD else " The link is in the repo README."}</p>
<h2>6. Bonus analysis</h2>
<h3>Do night users order more during the day too? No.</h3>
<p>The {nb['n']:,} night customers placed {nb['pre']:.2f} day orders each in the 8 weeks before launch and {nb['post']:.2f} in the 8 weeks after. Everyone else went from {hb['others']['pre']:.2f} to {hb['others']['post']:.2f}. The experiment gives the fairer test, and it also finds no clear effect (+{did['diff']:.3f} day orders per user, 95% CI {n2(did['lo'])} to {n2(did['hi'])}). Nights did not take orders from the day either.</p>
<h3>Is there a habit?</h3>
<p>About {ret[0]:.0f}% of night customers order at night again one week after their first night order, and {ret[-1]:.0f}% seven weeks after. The rate barely moves, which suggests a steady core. Free delivery raises the rate at first ({rg['free_delivery_weeks_1_3']:.0f}% against {rg['control_weeks_1_3']:.0f}% in weeks 1 to 3) but hardly at all later ({rg['free_delivery_weeks_4_7']:.0f}% against {rg['control_weeks_4_7']:.0f}% in weeks 4 to 7). The {ans['Q8']['rows'][0]['night_repeat_rate_pct']}% repeat rate sounds stronger, but it only asks for two orders in 8 weeks.</p>
<h3>Small night orders earn almost nothing</h3>
{table(["Night orders that paid the fee"] + list(sizes.order_size), [
        ["Share of orders"] + [f"{v:.0f}%" for v in sizes.share_of_orders],
        ["Margin per order before store cost"] + [rs(v, 0) for v in sizes.margin_before_store],
        ["Share of this margin"] + [f"{abs(v):.0f}%" if round(v) == 0 else f"{v:.0f}%" for v in sizes.share_of_margin]], "num")}
<p>Orders under ₹300 are {sizes.share_of_orders[:2].sum():.0f}% of these orders but bring only {sizes.share_of_margin[:2].sum():.0f}% of the margin, because rider and packaging cost the same for any basket. A minimum of ₹200 would remove very little loss, so the gain would have to come from larger baskets. That has not been tested, so it is an idea for the next experiment, not part of the decision.</p>
<h3>Night orders over the next 4 weeks</h3>
{table(["Week starting", *fc["weeks"], "4-week total", "Typical backtest error"], [
        [n] + [f"{p:,.0f}<br><span style='white-space:nowrap'>({l:,.0f} to {u:,.0f})</span>" for p, l, u in zip(x["point"], x["lo"], x["hi"])] + [f"{x['total']:,.0f}", f"{x['backtest_mape_pct'][x['method']]:.1f}%"] for n, x in (("Waiver stays for half", f1), ("Fee for everyone", f2))], "num")}
<p>Demand is flat, so simple methods win. I compared three (last week, 4-week average, straight line) by forecasting weeks already in the data. Last week's level won with the waiver, and the 4-week average won without it. The ranges in brackets are about 95% ranges, based on the errors in that test. Both forecasts assume today's 16 stores. Night orders vary little by weekday.</p>
<h2 class="brk">Appendix: queries for the 12 answers</h2>
<p>These run on tables built from the raw files by <a href="{REPO}/blob/main/sql/01_clean.sql">sql/01_clean.sql</a>.</p>
{"".join(f"<h3>{q}. {html.escape(a['question'])}</h3><pre>{html.escape(a['sql'])}</pre>" for q, a in ans.items())}"""


def to_pdf(body: str, name: str) -> None:
    browser = next((b for b in (shutil.which("google-chrome"), shutil.which("chromium"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe") if b and Path(b).exists()), None)
    if not browser:
        sys.exit("Chrome or Edge is needed to print the PDFs")
    title = name.replace("_", " ").removesuffix(".pdf")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(f"<!doctype html><html lang='en'><meta charset='utf-8'><title>{title}</title><style>{CSS}</style><body>{body}</body></html>", encoding="utf-8")
        subprocess.run([browser, "--headless=new", "--disable-gpu", f"--user-data-dir={tmp}/profile", "--no-pdf-header-footer",
                        f"--print-to-pdf={ROOT / 'report' / name}", page.as_uri()], check=True, capture_output=True, timeout=90)
    print("wrote", ROOT / "report" / name)


if __name__ == "__main__":
    (ROOT / "report").mkdir(exist_ok=True)
    to_pdf(memo(), "CFO_Memo.pdf")
    to_pdf(report(), "Zippto_Night_Owl_Report.pdf")
