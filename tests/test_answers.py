"""Recompute the 12 answers in pandas, straight from the raw CSVs, and compare them with the SQL answers.

Nothing here imports the project's cleaning code: two independent routes must give the same numbers.
"""
import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
pytestmark = pytest.mark.skipif(not (DATA / "orders.csv").exists(), reason="run python download_data.py first")

CITY = {"BEN": "Bengaluru", "MUM": "Mumbai", "GUR": "Gurugram", "HYD": "Hyderabad"}


@pytest.fixture(scope="module")
def sql():
    return {k: v["rows"] for k, v in json.loads((ROOT / "outputs/answers.json").read_text(encoding="utf-8")).items()}


@pytest.fixture(scope="module")
def raw():
    return pd.read_csv(DATA / "orders.csv")


@pytest.fixture(scope="module")
def orders(raw):
    utc = raw.created_at.str.endswith("Z")
    ts = pd.to_datetime(raw.created_at.str.rstrip("Z"), format="ISO8601")
    df = raw.assign(ts=ts.where(~utc, ts + pd.Timedelta(hours=5, minutes=30)), city=raw.store_id.str[1:4].map(CITY))  # city from the store, not the messy label
    df = df.drop_duplicates("order_id")
    refund = df[df.status == "REFUNDED"].assign(parent=lambda d: d.order_id.str[:-2]).groupby("parent").gmv.sum()
    df = df[(df.status == "DELIVERED") & ~df.is_test].copy()
    df["refund"] = -df.order_id.map(refund).fillna(0)
    df["night"] = df.ts.dt.hour < 4
    return df


@pytest.fixture(scope="module")
def launch(orders):
    df = orders[orders.ts >= "2026-09-28"].copy()
    rider = pd.read_csv(DATA / "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
    df["m"] = 0.22 * (df.gmv - df.discount) + df.delivery_fee - df.ts.dt.hour.map(rider) - 7
    return df


def night_day(rows, col):
    d = {r["band"]: r[col] for r in rows}
    return d["Night"], d["Day"]


def test_counts(sql, raw, orders):
    assert sql["Q1"][0]["delivered_orders"] == len(orders) == 316_981
    assert sql["Q10"][0]["duplicate_rows_removed"] == raw.duplicated("order_id").sum() == 3_702
    assert sql["Q11"][0]["utc_rows"] == raw.created_at.str.endswith("Z").sum() == 102_224


def test_no_night_orders_before_launch(orders):
    assert not orders[orders.ts < "2026-09-28"].night.any()


def test_gmv_share_and_aov(sql, launch):
    net = (launch.gmv - launch.refund).groupby(launch.city).sum().sort_values(ascending=False)
    assert [r["city"] for r in sql["Q2"]] == list(net.index)
    assert [r["net_gmv_inr"] for r in sql["Q2"]] == pytest.approx(net.tolist(), abs=0.01)
    assert sql["Q3"][0]["night_share_pct"] == pytest.approx(100 * launch.night.mean(), abs=0.005)
    aov = launch.groupby("night").gmv.mean()
    assert night_day(sql["Q4"], "aov_inr") == pytest.approx((aov[True], aov[False]), abs=0.0051)


def test_on_time_repeat_and_refunds(sql, launch):
    ot = 100 * (launch.delivered_minutes <= launch.promised_minutes).groupby(launch.night).mean()
    assert night_day(sql["Q5"], "on_time_pct") == pytest.approx((ot[True], ot[False]), abs=0.0051)
    assert sql["Q8"][0]["night_repeat_rate_pct"] == pytest.approx(100 * (launch[launch.night].customer_id.value_counts() >= 2).mean(), abs=0.0051)
    g = launch.groupby("night")[["refund", "gmv"]].sum()
    rate = 100 * g.refund / g.gmv
    assert night_day(sql["Q9"], "refund_rate_pct") == pytest.approx((rate[True], rate[False]), abs=0.0051)


def test_margins(sql, launch):
    n, d = launch[launch.night], launch[~launch.night]
    fixed = 16 * 56 * 2300
    assert night_day(sql["Q6"], "margin_per_order_inr") == pytest.approx(((n.m.sum() - fixed) / len(n), d.m.mean()), abs=0.0051)
    by_city = n.groupby("city").m.agg(["sum", "count"])
    city = ((by_city["sum"] - fixed / 4) / by_city["count"]).sort_values()
    assert sql["Q7"][0]["city"] == city.index[0] == "Hyderabad"
    assert [r["night_margin_per_order_inr"] for r in sql["Q7"]] == pytest.approx(city.tolist(), abs=0.0051)


def test_experiment(sql, launch):
    a = pd.read_csv(DATA / "experiment_assignment.csv")
    per = a.customer_id.map(launch[launch.night].customer_id.value_counts()).fillna(0).groupby(a.experiment_group).mean()
    rows = {r["experiment_group"]: r for r in sql["Q12"]}
    for g in per.index:
        assert rows[g]["night_orders_per_user"] == pytest.approx(per[g], abs=0.00006)
    assert rows["free_delivery"]["lift_vs_control_pct"] == pytest.approx(100 * (per["free_delivery"] / per["control"] - 1), abs=0.0051)
