"""Runs pipeline/transform.sql, which holds all silver and gold logic, then prints the quality checks."""
import os
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def main():
    os.chdir(ROOT)  # the SQL uses paths relative to the project folder
    for folder in ("lake/silver", "lake/gold", "warehouse"):
        Path(folder).mkdir(parents=True, exist_ok=True)
    warehouse = Path("warehouse/westvalley.duckdb")
    warehouse.unlink(missing_ok=True)
    con = duckdb.connect(str(warehouse))
    con.execute(Path("pipeline/transform.sql").read_text(encoding="utf-8"))
    checks = con.execute('SELECT "Status", "Check", "Result" FROM DataQuality').fetchall()
    for status, check, result in checks:
        print(f"{status:7} {check}: {result}")
    con.close()
    return sum(status == "Fail" for status, _, _ in checks)


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
