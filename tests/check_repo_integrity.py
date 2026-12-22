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

    # 4. Validate publish-safe powerbi_aggregate.csv has no PII and reconciles
    with (ROOT / "powerbi_aggregate.csv").open(encoding="utf-8", newline="") as fp:
        reader = csv.DictReader(fp)
        cols = set(reader.fieldnames or [])
        assert not (cols & PII_COLUMNS), f"PII columns found in aggregate CSV: {cols & PII_COLUMNS}"
        total_orders = sum(int(row["orders"]) for row in reader)
    assert total_orders == results["delivered_since_launch"], (
        f"Aggregate orders {total_orders} != results.json {results['delivered_since_launch']}"
    )

    # 5. Validate analysis.sql contains all 12 numbered queries
    sql_text = (ROOT / "analysis.sql").read_text(encoding="utf-8")
    missing_q = [f"Q{i}" for i in range(1, 13) if f"-- Q{i}:" not in sql_text]
    assert not missing_q, f"Missing labeled queries in analysis.sql: {missing_q}"

    print("ALL REPO INTEGRITY CHECKS PASSED")


if __name__ == "__main__":
    main()
