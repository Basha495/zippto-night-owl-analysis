"""The dashboard and the 'Ask the data' box must agree with the answer table. Needs only committed files."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import ask  # noqa: E402
from metrics import build_sql, connect  # noqa: E402

ANS = {k: v["rows"] for k, v in json.loads((ROOT / "outputs/answers.json").read_text(encoding="utf-8")).items()}


@pytest.fixture(scope="module")
def con():
    return connect()


def kpis(app):
    return {m.label: m.value for m in app.metric[:6]}


def test_dashboard_loads_filters_and_drills():
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=90).run()
    assert not app.exception
    assert kpis(app)["Delivered orders"] == "173,726"
    app.multiselect[1].select("00-02 Night").select("02-04 Night").run()
    k = kpis(app)
    assert not app.exception
    assert k["Delivered orders"] == "29,343"
    assert k["Average order value"] == f"₹{ANS['Q4'][0]['aov_inr']}"
    assert k["Margin per order"] == f"−₹{-ANS['Q6'][0]['margin_per_order_inr']}"
    assert k["Repeat rate"] == f"{ANS['Q8'][0]['night_repeat_rate_pct']:.1f}%"
    assert k["On-time %"] == f"{ANS['Q5'][0]['on_time_pct']:.1f}%"
    app.selectbox(key="d_city").select("Mumbai").run()
    app.selectbox(key="d_store").select("SMUM01").run()
    app.selectbox(key="d_week").select(9).run()
    assert not app.exception
    app.select_slider[0].set_value((1, 8)).run()          # night bands before launch: nothing to show
    assert not app.exception and app.info


def test_weekly_charts_run_in_date_order():
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=90).run()
    app.select_slider[0].set_value((1, 16)).run()         # day orders start in week 1, night orders only in week 9
    chart = json.loads(app.get("plotly_chart")[0].proto.spec)
    axis = chart["layout"]["xaxis"].get("categoryarray") or dict.fromkeys(x for trace in chart["data"] for x in trace["x"])
    assert [int(x[1:].split("<")[0]) for x in axis] == list(range(1, 17))


@pytest.mark.parametrize("question, metric, expected", [
    ("what is the most negative margin per night order by city", "margin", ANS["Q7"][0]["night_margin_per_order_inr"]),
    ("How much money are nights losing?", "pnl", -631513.43),
    ("Do night users come back?", "repeat_rate", ANS["Q8"][0]["night_repeat_rate_pct"]),
    ("how many night orders since launch", "orders", 29343),
    ("delivered orders all 16 weeks", "orders", ANS["Q1"][0]["delivered_orders"]),
    ("net gmv ranked by city", "net_gmv", ANS["Q2"][0]["net_gmv_inr"]),
    ("night refund rate", "refund_rate", ANS["Q9"][0]["refund_rate_pct"]),
])
def test_ask_gives_the_right_number(con, question, metric, expected):
    r = ask.answer(con, question)
    assert r["metric"] == metric
    assert float(r["table"][metric][0]) == pytest.approx(expected, abs=0.006)


@pytest.mark.parametrize("question, city", [
    ("Which city has the highest night loss?", "Hyderabad"),
    ("Which city has the biggest loss per night order?", "Hyderabad"),
    ("Rank cities by night loss", "Hyderabad"),
    ("Which city has the lowest night loss?", "Bengaluru"),
    ("Which city has the best night margin?", "Bengaluru"),
    ("Which city has the worst night margin?", "Hyderabad"),
])
def test_ask_puts_the_biggest_loss_first(con, question, city):
    assert ask.answer(con, question)["table"]["city"][0] == city


def test_ask_puts_the_most_late_deliveries_first(con):
    on_time = ask.answer(con, "Which city has the most late deliveries at night?")["table"]["on_time"]
    assert on_time[0] == on_time.min()


@pytest.mark.parametrize("question", ["orders in Delhi", "why do nights lose money", "hello", "margin for electronics", "'; DROP TABLE orders; --"])
def test_ask_refuses_instead_of_guessing(con, question):
    assert "error" in ask.answer(con, question)


@pytest.mark.parametrize("question", ask.EXAMPLES)
def test_example_questions_work(con, question):
    assert "table" in ask.answer(con, question)


def test_order_sizes_match_the_orders(con):
    sizes = pd.read_csv(ROOT / "outputs/margin_by_order_size.csv")
    n, margin, small = con.execute("""SELECT count(*), sum(margin + store_cost), sum(CASE WHEN gmv < 200 THEN 1 ELSE 0 END)
        FROM orders WHERE band = 'Night' AND experiment_group = 'control'""").fetchone()
    assert sizes.orders.sum() == n and sizes.orders[0] == small
    assert (sizes.orders * sizes.margin_before_store).sum() == pytest.approx(margin, abs=5)
    assert sizes.share_of_margin.sum() == pytest.approx(100, abs=0.01)


def test_margin_steps_add_up():
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=90).run()
    charts = [json.loads(c.proto.spec)["data"][0] for c in app.get("plotly_chart")]
    steps = next(c for c in charts if c["type"] == "waterfall")
    assert sum(steps["y"]) == pytest.approx(ANS["Q6"][0]["margin_per_order_inr"], abs=0.006)
    assert steps["text"][-1] == f"−₹{-ANS['Q6'][0]['margin_per_order_inr']}"


def test_cleaning_steps_end_at_the_clean_orders():
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=90).run()
    table = next(d.value for d in app.dataframe if "Rows left" in d.value)
    assert table["Rows left"].iloc[-1] == f"{ANS['Q1'][0]['delivered_orders']:,}"


def test_store_cost_is_fully_allocated(con):
    assert con.execute("SELECT sum(store_cost) FROM orders").fetchall()[0][0] == pytest.approx(16 * 56 * 2300, abs=1)


def test_no_original_ids_in_app_data(con):
    cols = {r[0] for r in con.execute("DESCRIBE orders").fetchall()}
    assert not cols & {"order_id", "customer_id", "rider_id"}
