"""Metric definitions shared by the dashboard and the 'Ask the data' tab, so both always agree."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent

# name -> (label, SQL aggregate, format)
METRICS = {
    "orders": ("Delivered orders", "count(*)", "{:,.0f}"),
    "gmv": ("GMV", "sum(gmv)", "₹{:,.0f}"),
    "net_gmv": ("Net GMV", "sum(gmv - refund_gmv)", "₹{:,.0f}"),
    "aov": ("Average order value", "avg(gmv)", "₹{:,.2f}"),
    "margin": ("Margin per order", "avg(margin)", "₹{:,.2f}"),
    "pnl": ("Total contribution", "sum(margin)", "₹{:,.0f}"),
    "on_time": ("On-time %", "100.0 * avg(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END)", "{:.1f}%"),
    "minutes": ("Average delivery minutes", "avg(delivered_minutes)", "{:.1f}"),
    "refund_rate": ("Refund rate", "100.0 * sum(refund_gmv) / sum(gmv)", "{:.2f}%"),
    "customers": ("Customers", "count(DISTINCT customer_no)", "{:,.0f}"),
    "repeat_rate": ("Repeat rate", None, "{:.1f}%"),          # needs a per-customer step, see build_sql
}
DIMENSIONS = {
    "city": ("City", "city"), "store": ("Store", "store_id"), "band": ("Night or day", "band"),
    "hour_band": ("Hour band", "hour_band"), "hour": ("Hour", "hour"), "week": ("Week", "week"),
    "arm": ("Experiment group", "experiment_group"), "promo": ("Promo code", "promo_code"),
    "date": ("Date", "CAST(ts_ist AS DATE)"),
}


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"""CREATE TABLE orders AS SELECT * REPLACE (CAST(gmv AS DOUBLE) AS gmv, CAST(discount AS DOUBLE) AS discount,
        CAST(refund_gmv AS DOUBLE) AS refund_gmv) FROM read_parquet('{(ROOT / "app_data/orders.parquet").as_posix()}')""")
    # The app only reads its own table: no file or network access, no setting changes.
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con


def build_sql(metrics: list, dims: list, where: str = "TRUE", order: str = "") -> str:
    """One SELECT giving the metrics for each combination of the dimensions."""
    cols = [f"{DIMENSIONS[d][1]} AS {d}" for d in dims]
    plain = [f"{METRICS[m][1]} AS {m}" for m in metrics if m != "repeat_rate"]
    group = f" GROUP BY {', '.join(str(i + 1) for i in range(len(dims)))}" if dims else ""
    order = f" ORDER BY {order or ', '.join(dims)}" if dims else ""
    main = f"SELECT {', '.join(cols + plain)} FROM orders WHERE {where}{group}"
    if "repeat_rate" not in metrics:
        return main + order
    # Repeat rate counts customers, not orders: % of customers with 2+ orders inside the selection
    per = f"SELECT {', '.join(cols + ['customer_no', 'count(*) AS n'])} FROM orders WHERE {where} GROUP BY ALL"
    rep = f"SELECT {', '.join(dims + ['100.0 * avg(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS repeat_rate'])} FROM ({per}){group}"
    if not plain:
        return rep + order
    if not dims:
        return f"SELECT * FROM ({main}) CROSS JOIN ({rep})"
    return f"SELECT * FROM ({main}) JOIN ({rep}) USING ({', '.join(dims)}){order}"


def fmt(metric: str, value) -> str:
    if value is None or value != value:
        return "n/a"
    text = METRICS[metric][2].format(value)
    return text.replace("₹-", "−₹")
