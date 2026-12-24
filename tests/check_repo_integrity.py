"""Lightweight repository integrity checks (runs in CI without raw CSVs)."""

from __future__ import annotations

import csv
import json
import py_compile
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_TRACKED = {
    "data/orders.csv",
    "data/customers.csv",
    "data/experiment_assignment.csv",
    "data/riders.csv",
    "data/zippto_night_owl_v1.1.zip",
    "cleaned_orders.csv",
}
PII_COLUMNS = {"order_id", "customer_id", "rider_id"}


def main() -> None:
    # 1. Syntax-check every Python file in the repo
    for py_file in sorted(ROOT.rglob("*.py")):
        if ".venv" in py_file.parts or "__pycache__" in py_file.parts:
            continue
        py_compile.compile(str(py_file), doraise=True)

    # 2. Confirm no large raw CSVs or extracts are tracked in Git
    tracked = set(
        subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    )
    leaked = sorted(tracked & FORBIDDEN_TRACKED)
    assert not leaked, f"Forbidden large raw files tracked in Git: {leaked}"

    # 3. Validate results.json schema and M1 integrity assertions
    results = json.loads((ROOT / "results.json").read_text(encoding="utf-8"))
    assert results["raw_rows"] == 340249, "Unexpected raw_rows"
    assert results["delivered_clean_all"] == 316981, "Unexpected delivered_clean_all"
    assert results["delivered_since_launch"] == 173726, "Unexpected delivered_since_launch"
    assert results["duplicate_rows_removed"] == 3702, "Unexpected duplicate_rows_removed"
    assert results["raw_utc_rows"] == 102224, "Unexpected raw_utc_rows"
    checks = results["m1_audit"]["integrity_checks_all_zero"]
    assert all(v == 0 for v in checks.values()), f"Non-zero integrity checks: {checks}"

    # 4. Validate publish-safe aggregate CSVs have no PII and reconcile
    for agg_name in ["powerbi_aggregate.csv", "store_economics_aggregate.csv"]:
        agg_path = ROOT / agg_name
        if not agg_path.exists():
            continue
        with agg_path.open(encoding="utf-8", newline="") as fp:
            reader = csv.DictReader(fp)
            cols = set(reader.fieldnames or [])
            assert not (cols & PII_COLUMNS), f"PII columns found in {agg_name}: {cols & PII_COLUMNS}"
            total_orders = sum(int(row["orders"]) for row in reader)
        assert total_orders == results["delivered_since_launch"], (
            f"{agg_name} orders {total_orders} != results.json {results['delivered_since_launch']}"
        )

    # 4b. Validate unit_economics_summary.json if present
    ue_path = ROOT / "unit_economics_summary.json"
    if ue_path.exists():
        ue = json.loads(ue_path.read_text(encoding="utf-8"))
        assert len(ue["store_night_matrix"]) == 16, "Expected 16 night-enabled stores"
        assert len(ue["turnaround_scenarios_56n"]) >= 5, "Expected turnaround scenarios"

    # 4c. Validate experiment_summary.json if present
    exp_path = ROOT / "experiment_summary.json"
    if exp_path.exists():
        exp = json.loads(exp_path.read_text(encoding="utf-8"))
        srm = exp["srm_and_balance"]["srm"]
        assert srm["free_delivery"] + srm["control"] == 42000, "Expected 42,000 assigned users"
        assert srm["pass_alpha_0_01"] is True, "SRM check failed"
        assert exp["population"]["post_launch_orders"] == results["delivered_since_launch"], (
            "experiment_summary post_launch_orders != results.json delivered_since_launch"
        )
        assert len(exp["novelty_decay"]["weekly_table"]) == 8, "Expected 8 weekly decay rows"
        assert len(exp["bonus_forecast_enhanced"]["dow_seasonality"]) == 7, "Expected 7 DOW rows"
        assert len(exp["bonus_forecast_enhanced"]["daily_forecast_28d"]) == 28, "Expected 28 forecast days"

    # 4c. Validate experiment_summary.json if present
    exp_path = ROOT / "experiment_summary.json"
    if exp_path.exists():
        exp = json.loads(exp_path.read_text(encoding="utf-8"))
        assert exp["population"]["assigned_users"] == 42000, "Expected 42,000 assigned users"
        assert exp["srm_and_balance"]["srm"]["pass_alpha_0_01"] is True, "SRM check failed"
        assert len(exp["novelty_decay"]["weekly_table"]) == 8, "Expected 8 weekly novelty rows"
        assert len(exp["bonus_forecast_enhanced"]["control_steady_state_scaled_42k"]["forecast_weeks_9_12"]) == 4, (
            "Expected 4 forecast weeks"
        )

    # 5. Validate analysis.sql contains all 12 numbered queries
    sql_text = (ROOT / "analysis.sql").read_text(encoding="utf-8")
    missing_q = [f"Q{i}" for i in range(1, 13) if f"-- Q{i}:" not in sql_text]
    assert not missing_q, f"Missing labeled queries in analysis.sql: {missing_q}"

    print("ALL REPO INTEGRITY CHECKS PASSED")


if __name__ == "__main__":
    main()
