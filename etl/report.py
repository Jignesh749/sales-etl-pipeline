"""Run the named queries in sql/reports.sql and print / save the results."""
from __future__ import annotations

import argparse
import re
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def load_queries() -> dict[str, str]:
    text = (ROOT / "sql" / "reports.sql").read_text()
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def main(db: Path, out: Path | None) -> None:
    con = sqlite3.connect(db)
    if out:
        out.mkdir(parents=True, exist_ok=True)
    for name, sql in load_queries().items():
        df = pd.read_sql_query(sql, con)
        print(f"\n== {name} ==\n{df.to_string(index=False)}")
        if out:
            df.to_csv(out / f"{name}.csv", index=False)
    rej = pd.read_sql_query("SELECT reason, COUNT(*) AS rows FROM rejected_rows GROUP BY reason ORDER BY rows DESC", con)
    print(f"\n== rejected rows by reason ==\n{rej.to_string(index=False)}")
    con.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/warehouse.db")
    ap.add_argument("--out", default="reports")
    a = ap.parse_args()
    main(Path(a.db), Path(a.out) if a.out else None)
