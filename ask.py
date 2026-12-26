"""Ask the data: turns a plain-English question into SQL on the clean orders table.

Rule-based on purpose, not a language model: it recognises a fixed set of metrics, breakdowns
and filters, always shows its SQL, and says so when it does not understand. It cannot invent a number.
"""
import re

from metrics import DIMENSIONS, METRICS, build_sql, fmt

METRIC_WORDS = [  # first match wins, so specific phrases come first
    ("repeat_rate", r"repeat(?: rate| purchase)?s?|come back|reorder(?:ed)?"),
    ("refund_rate", r"refund(?:ed|s)?(?: rate)?"),
    ("on_time", r"on[- ]?time(?: rate| %)?|punctual|late deliver(?:y|ies)"),
    ("minutes", r"delivery (?:time|minutes)|how (?:fast|long|slow)|speed|minutes"),
    ("aov", r"aov|average order(?: value)?|basket(?: size)?|order value"),
    ("net_gmv", r"net gmv"),
    ("pnl", r"total (?:contribution|margin|loss|profit)|p&l|pnl|how much (?:money )?(?:do|did|are|is).{0,20}(?:los|mak)(?:e|ing)|money"),
    ("margin", r"(?:contribution )?margins?(?: per order)?|profitab(?:le|ility)|profits?|loss(?:es)?"),
    ("gmv", r"gmv|sales|revenue"),
    ("customers", r"(?:how many )?(?:customers|users|buyers)"),
    ("orders", r"(?:how many |number of )?(?:delivered )?orders?|volume|demand"),
]
DIM_WORDS = [
    ("hour_band", r"hour[- ]?bands?|time slots?|time of day"), ("hour", r"hours?|hourly"), ("city", r"city|cities"),
    ("store", r"stores?"), ("week", r"weeks?|weekly|over time|trend"), ("date", r"dates?"),
    ("arm", r"experiment(?: groups?)?|groups?|arms?"), ("promo", r"promos?(?: codes?)?"),
]
CITY_WORDS = {"Bengaluru": r"bengaluru|bangalore|blr", "Mumbai": r"mumbai|bombay",
              "Gurugram": r"gurugram|gurgaon", "Hyderabad": r"hyderabad|hyd"}
FILLER = set("""a an and are at be been by did do does each every for from give had has have how i in is it its many me much of on or
per show since so tell than that the their them there these this to us was we were what whats which with would you your compare versus vs
between please split breakdown broken down after launch all most least highest lowest best worst top bottom biggest smallest ranked rank
negative positive only while when where who rate value percent percentage % average total number""".split())
REFUSE = r"\b(why|should|predict|forecast|will|next (?:week|month)|cause[sd]?|what if)\b"
EXAMPLES = ["Which city has the worst night margin per order?", "On-time % for night vs day",
            "Night orders by week for free delivery vs control", "Repeat rate at night in Mumbai",
            "Refund rate by hour band", "Night margin by store in Gurugram"]


def parse(question: str) -> dict:
    q = " " + question.lower().replace("?", " ").replace(",", " ") + " "
    if re.search(REFUSE, q):
        return {"error": "I can only report what is in the orders data. For causes, forecasts and what-ifs, see the Experiment and Decision tabs."}
    rest, metric = q, None

    def take(pattern: str) -> bool:
        nonlocal rest
        hit = re.search(rf"\b(?:{pattern})(?!\w)", rest)
        if hit:
            rest = re.sub(rf"\b(?:{pattern})(?!\w)", " ", rest)
        return bool(hit)

    where, dims, notes = [], [], []
    if take(r"before launch|pre[- ]?launch"):
        where.append("week <= 8"); notes.append("before launch")
    elif take(r"all 16 weeks|16 weeks|all weeks"):
        notes.append("all 16 weeks")
    else:
        where.append("week >= 9"); notes.append("since launch")
    m = re.search(r"\blaunch week (\d+)\b", rest)
    if m:
        where.append(f"week = {int(m[1]) + 8}"); notes.append(f"launch week {m[1]}"); rest = rest.replace(m[0], " ")
    else:
        m = re.search(r"\bweek (\d+)\b", rest)
        if m:
            where = [f"week = {int(m[1])}"]; notes = [f"week {m[1]} of 16"]; rest = rest.replace(m[0], " ")

    free, ctl = take(r"free[- ]delivery|waiver|treatment"), take(r"control")
    if free and ctl:
        dims.append("arm")
    elif free or ctl:
        g = "free_delivery" if free else "control"
        where.append(f"experiment_group = '{g}'"); notes.append(g.replace("_", " ") + " group")

    # Night/day is read before the metric, so "margin per night order" keeps its "night"
    if take(r"(?:by|per|each) day|daily"):
        dims.append("date")
    night, day = take(r"nights?|midnight|night-?time"), take(r"days?|daytime")
    rest = re.sub(r"\s+", " ", rest)
    for name, pattern in METRIC_WORDS:
        if metric is None and take(pattern):
            metric = name
    if night and day:
        dims.append("band")
    elif night or day:
        band = "Night" if night else "Day"
        where.append(f"band = '{band}'"); notes.append(f"{band.lower()} orders")
    cities = [c for c, pattern in CITY_WORDS.items() if take(pattern)]
    if cities:
        where.append(f"city IN ({', '.join(repr(c) for c in cities)})"); notes.append(" and ".join(cities))
        if len(cities) > 1:
            dims.append("city")
    for name, pattern in DIM_WORDS:
        if take(pattern) and name not in dims:
            dims.append(name)
    if metric is None:                                   # leftovers such as "orders" after a repeat-rate match are fine
        return {"error": "I did not find a metric in that. Try orders, GMV, AOV, margin, repeat rate, on-time %, refund rate or delivery minutes."}
    for _, pattern in METRIC_WORDS:
        take(pattern)
    ignored = [w for w in re.findall(r"[a-z&%]+", rest) if w not in FILLER]
    order = ""
    if dims and re.search(r"\b(worst|lowest|least|bottom|smallest|most negative)\b", q):
        order = f"{metric} {'DESC' if metric in ('minutes', 'refund_rate') and 'worst' in q else 'ASC'}"
    elif dims and re.search(r"\b(best|highest|most|top|biggest|rank|ranked|which)\b", q):
        order = f"{metric} {'ASC' if metric in ('minutes', 'refund_rate') and 'best' in q else 'DESC'}"
    # "Highest loss" means the lowest margin, and "most late deliveries" the lowest on-time %
    if order and re.search(r"\b(loss|losses|late)\b", q) and not re.search(r"\b(worst|best|most negative)\b", q):
        order = order.replace("DESC", "ASC") if order.endswith("DESC") else order.replace("ASC", "DESC")
    return {"metric": metric, "dims": dims, "where": " AND ".join(where) or "TRUE", "order": order, "notes": notes, "ignored": ignored}


def answer(con, question: str) -> dict:
    p = parse(question)
    if "error" in p:
        return p
    if p["ignored"]:
        return {"error": f"I do not know what to do with: {', '.join(p['ignored'])}. I would rather not guess. Try rephrasing without it."}
    metrics = [p["metric"]] + ([] if p["metric"] == "orders" else ["orders"])
    sql = build_sql(metrics, p["dims"], p["where"], p["order"])
    df = con.execute(sql).df()
    if df.empty or not df["orders"].sum():
        return {"error": "No delivered orders match that."}
    label, scope = METRICS[p["metric"]][0], ", ".join(p["notes"])
    if not p["dims"]:
        text = f"**{label}: {fmt(p['metric'], df[p['metric']][0])}** ({scope})"
    elif p["order"]:
        top = df.iloc[0]
        text = f"**{', '.join(str(top[d]) for d in p['dims'])}: {fmt(p['metric'], top[p['metric']])}** comes first on {label.lower()} ({scope})"
    else:
        text = f"**{label}** by {' and '.join(DIMENSIONS[d][0].lower() for d in p['dims'])} ({scope})"
    return {"text": text, "table": df, "sql": sql, **p}
