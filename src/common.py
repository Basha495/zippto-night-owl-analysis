"""Shared helpers: paths, the DuckDB build, and small statistics functions."""
import json
from pathlib import Path

import duckdb
import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
NIGHTS = 56
STORE_COST = 2300.0


def build() -> duckdb.DuckDBPyConnection:
    """Run 01_clean.sql on the raw CSVs and return the connection."""
    con = duckdb.connect()
    con.execute(f"SET file_search_path = '{ROOT.as_posix()}'")
    con.execute((ROOT / "sql/01_clean.sql").read_text(encoding="utf-8"))
    return con


def welch(a, b) -> dict:
    """Difference in means a - b, Welch 95% CI and p-value."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    r = stats.ttest_ind(a, b, equal_var=False)
    ci = r.confidence_interval(0.95)
    return dict(free=a.mean(), control=b.mean(), diff=a.mean() - b.mean(),
                lo=ci.low, hi=ci.high, p=float(r.pvalue))


def lift_ci(a, b) -> dict:
    """Relative lift mean(a)/mean(b) - 1, with a 95% CI by the delta method on the log ratio."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    ratio = a.mean() / b.mean()
    se = np.sqrt(a.var(ddof=1) / len(a) / a.mean() ** 2 + b.var(ddof=1) / len(b) / b.mean() ** 2)
    return dict(lift=100 * (ratio - 1), lift_lo=100 * (ratio * np.exp(-1.96 * se) - 1),
                lift_hi=100 * (ratio * np.exp(1.96 * se) - 1))


def save_json(name: str, obj) -> None:
    def conv(o):
        if isinstance(o, np.generic):
            return o.item()
        raise TypeError(type(o))
    (OUT / name).write_text(json.dumps(obj, indent=1, default=conv, ensure_ascii=False) + "\n", encoding="utf-8")
