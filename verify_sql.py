"""Verify all 12 SQL queries in analysis.sql against results.json using SQLite."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"


def load_tables(conn: sqlite3.Connection) -> None:
    raw = pd.read_csv(DATA_DIR / "orders.csv", usecols=["order_id", "created_at", "status", "is_test"])
    raw["is_test"] = raw["is_test"].astype(int)
    raw.to_sql("raw_orders", conn, index=False, if_exists="replace")

    dedup = raw.sort_values(["order_id"]).drop_duplicates("order_id", keep="last")
    clean_all = dedup[(dedup["status"] == "DELIVERED") & (dedup["is_test"] == 0)]
    clean_all.to_sql("clean_orders_all", conn, index=False, if_exists="replace")

    launch = pd.read_csv(
        ROOT / "cleaned_orders.csv",
        usecols=[
            "order_id",
            "customer_id",
            "city_clean",
            "band",
            "gmv",
            "refund",
            "net_revenue",
            "rider_cost",
            "packaging",
            "store_cost",
            "margin",
            "delivered_minutes",
            "promised_minutes",
        ],
    )
    launch.to_sql("launch_orders", conn, index=False, if_exists="replace")

    assign = pd.read_csv(DATA_DIR / "experiment_assignment.csv", usecols=["customer_id", "experiment_group"])
    assign.to_sql("assignment", conn, index=False, if_exists="replace")


def parse_queries(sql_text: str) -> dict[str, str]:
    queries: dict[str, str] = {}
    current_key = None
    buf: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("-- Q"):
            current_key = stripped.split(":")[0].replace("-- ", "").strip()
            buf = []
        elif stripped.startswith("--") or not stripped:
            continue
        else:
            buf.append(line)
            if stripped.endswith(";") and current_key:
                queries[current_key] = "\n".join(buf)
                current_key = None
                buf = []
    return queries


def main() -> None:
    results = json.loads((ROOT / "results.json").read_text(encoding="utf-8"))
    queries = parse_queries((ROOT / "analysis.sql").read_text(encoding="utf-8"))
    assert len(queries) == 12, f"Expected 12 queries, found {len(queries)}"

    conn = sqlite3.connect(":memory:")
    load_tables(conn)

    outputs = {}
    for key, q in queries.items():
        outputs[key] = pd.read_sql_query(q, conn)

    # Reconcile every single SQL answer against results.json
    assert int(outputs["Q1"].iloc[0, 0]) == results["delivered_clean_all"], "Q1 mismatch"
    q2_map = dict(zip(outputs["Q2"]["city_clean"], outputs["Q2"]["net_gmv_inr"]))
    for city, val in results["city_net_gmv"].items():
        assert abs(q2_map[city] - round(val, 2)) < 0.02, f"Q2 mismatch for {city}"
    assert abs(float(outputs["Q3"].iloc[0, 0]) - round(results["night_share_pct"], 2)) < 0.01, "Q3 mismatch"
    for band in ["Night", "Day"]:
        assert abs(
            float(outputs["Q4"].loc[outputs["Q4"]["band"] == band, "aov_inr"].iloc[0])
            - round(results["aov"][band], 2)
        ) < 0.01, f"Q4 mismatch for {band}"
        assert abs(
            float(outputs["Q5"].loc[outputs["Q5"]["band"] == band, "on_time_pct"].iloc[0])
            - round(results["on_time_pct"][band], 2)
        ) < 0.01, f"Q5 mismatch for {band}"
        assert abs(
            float(outputs["Q6"].loc[outputs["Q6"]["band"] == band, "margin_per_order_inr"].iloc[0])
            - round(results["margin_per_order"][band], 2)
        ) < 0.01, f"Q6 mismatch for {band}"
        assert abs(
            float(outputs["Q9"].loc[outputs["Q9"]["band"] == band, "refund_rate_pct"].iloc[0])
            - round(results["refund_rate_pct"][band], 2)
        ) < 0.01, f"Q9 mismatch for {band}"
    assert outputs["Q7"].iloc[0, 0] == min(results["city_night_margin"], key=results["city_night_margin"].get), "Q7 mismatch"
    assert abs(float(outputs["Q8"].iloc[0, 0]) - round(results["night_repeat_pct"], 2)) < 0.01, "Q8 mismatch"
    assert int(outputs["Q10"].iloc[0, 0]) == results["duplicate_rows_removed"], "Q10 mismatch"
    assert int(outputs["Q11"].iloc[0, 0]) == results["raw_utc_rows"], "Q11 mismatch"

    q12 = outputs["Q12"].set_index("experiment_group")
    for grp in ["free_delivery", "control"]:
        assert abs(
            float(q12.loc[grp, "night_orders_per_user"])
            - round(results["experiment"][grp]["mean_night_orders"], 6)
        ) < 1e-6, f"Q12 mismatch for {grp}"

    lift_sql = 100.0 * (
        float(q12.loc["free_delivery", "night_orders_per_user"])
        / float(q12.loc["control", "night_orders_per_user"])
        - 1.0
    )
    assert abs(lift_sql - results["experiment_lift_pct"]) < 0.01, "Q12 lift mismatch"

    print("ALL 12 SQL QUERIES RECONCILED 100% AGAINST results.json")
    for key in [f"Q{i}" for i in range(1, 13)]:
        print(f"\n--- {key} ---")
        print(outputs[key].to_string(index=False))
    print(f"\nQ12 lift (%): {lift_sql:.2f}%")


if __name__ == "__main__":
    main()
