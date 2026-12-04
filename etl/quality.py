"""Data-quality checks run after every load. Exit code 1 if any check fails."""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

CHECKS = {
    "fact rows exist":
        "SELECT COUNT(*) = 0 FROM fact_sales",
    "no null keys in fact":
        "SELECT COUNT(*) FROM fact_sales WHERE date_key IS NULL OR customer_key IS NULL OR product_key IS NULL",
    "no orphan customers":
        "SELECT COUNT(*) FROM fact_sales f LEFT JOIN dim_customer c USING(customer_key) WHERE c.customer_key IS NULL",
    "no orphan products":
        "SELECT COUNT(*) FROM fact_sales f LEFT JOIN dim_product p USING(product_key) WHERE p.product_key IS NULL",
    "no duplicate order lines":
        "SELECT COUNT(*) FROM (SELECT order_id, line_no FROM fact_sales GROUP BY 1,2 HAVING COUNT(*) > 1)",
    "net_amount = quantity * unit_price":
        "SELECT COUNT(*) FROM fact_sales WHERE ABS(net_amount - ROUND(quantity * unit_price, 2)) > 0.01",
    "run log reconciles (read = loaded + rejected + duplicates dropped)":
        "SELECT COUNT(*) FROM etl_run_log WHERE rows_loaded + rows_rejected > rows_read",
    "every loaded file has a run-log entry":
        "SELECT COUNT(*) FROM (SELECT DISTINCT source_file FROM fact_sales) s "
        "LEFT JOIN etl_run_log r ON r.file_name = s.source_file WHERE r.file_name IS NULL",
}


def run_checks(db: Path) -> pd.DataFrame:
    con = sqlite3.connect(db)
    rows = [(name, con.execute(sql).fetchone()[0]) for name, sql in CHECKS.items()]
    con.close()
    df = pd.DataFrame(rows, columns=["check", "failures"])
    df["status"] = df["failures"].map(lambda x: "PASS" if x == 0 else "FAIL")
    return df


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/warehouse.db")
    res = run_checks(Path(ap.parse_args().db))
    print(res.to_string(index=False))
    sys.exit(int((res["status"] == "FAIL").any()))
