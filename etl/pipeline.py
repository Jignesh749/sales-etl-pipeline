"""Incremental ETL: raw daily order CSVs -> cleaned star schema in SQLite.

Run:  python -m etl.pipeline --raw data/raw --db data/warehouse.db
Each run only loads order files newer than the stored watermark, so it can be
scheduled daily and re-run safely (idempotent: reloading a file replaces its rows).
"""
from __future__ import annotations

import argparse
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("etl")


def connect(db: Path) -> sqlite3.Connection:
    con = sqlite3.connect(db)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript((ROOT / "sql" / "schema.sql").read_text())
    return con


# ---------- transform helpers ----------
def parse_price(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(r"[$,\s]", "", regex=True), errors="coerce")


def parse_date(s: pd.Series) -> pd.Series:
    iso = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    dmy = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    return iso.fillna(dmy)


def clean_orders(raw: pd.DataFrame, known_products: set[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (clean rows, rejected rows with a reason)."""
    df = raw.copy()
    df["raw_row"] = raw.astype(object).fillna("").astype(str).agg("|".join, axis=1)
    df = df.drop_duplicates(subset=[c for c in raw.columns])
    df["order_date"] = parse_date(df["order_date"])
    df["unit_price"] = parse_price(df["unit_price"])
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")

    reason = pd.Series("", index=df.index)
    reason[df["customer_id"].isna() | (df["customer_id"].astype(str).str.strip() == "")] = "missing customer_id"
    reason[(reason == "") & ~df["product_id"].isin(known_products)] = "unknown product_id"
    reason[(reason == "") & df["order_date"].isna()] = "unparseable order_date"
    reason[(reason == "") & (df["unit_price"].isna() | (df["unit_price"] <= 0))] = "invalid unit_price"
    reason[(reason == "") & (df["quantity"].isna() | (df["quantity"] == 0))] = "invalid quantity"

    rejected = df[reason != ""].assign(reason=reason[reason != ""])
    good = df[reason == ""].copy()
    good["line_no"] = good.groupby("order_id").cumcount() + 1
    good["quantity"] = good["quantity"].astype(int)
    good["net_amount"] = (good["quantity"] * good["unit_price"]).round(2)
    good["is_return"] = (good["quantity"] < 0).astype(int)
    return good, rejected


# ---------- load steps ----------
def load_dimensions(con: sqlite3.Connection, raw: Path) -> None:
    cust = pd.read_csv(raw / "customers.csv", dtype=str)
    con.executemany(
        """INSERT INTO dim_customer(customer_id,name,province,city,signup_date) VALUES(?,?,?,?,?)
           ON CONFLICT(customer_id) DO UPDATE SET name=excluded.name, province=excluded.province,
           city=excluded.city, signup_date=excluded.signup_date""",
        cust[["customer_id", "name", "province", "city", "signup_date"]].itertuples(index=False, name=None))
    prod = pd.read_csv(raw / "products.csv")
    con.executemany(
        """INSERT INTO dim_product(product_id,product_name,category,list_price) VALUES(?,?,?,?)
           ON CONFLICT(product_id) DO UPDATE SET product_name=excluded.product_name,
           category=excluded.category, list_price=excluded.list_price""",
        prod[["product_id", "product_name", "category", "list_price"]].itertuples(index=False, name=None))
    con.commit()


def ensure_dates(con: sqlite3.Connection, dates: pd.Series) -> None:
    rows = [(int(d.strftime("%Y%m%d")), d.date().isoformat(), d.year, d.month, d.weekday(), int(d.weekday() >= 5))
            for d in pd.to_datetime(dates.dropna().unique())]
    con.executemany("INSERT OR IGNORE INTO dim_date VALUES(?,?,?,?,?,?)", rows)


def load_file(con: sqlite3.Connection, path: Path) -> dict:
    raw = pd.read_csv(path, dtype=str, keep_default_na=False).replace({"": None})
    known = {r[0] for r in con.execute("SELECT product_id FROM dim_product")}
    good, rejected = clean_orders(raw, known)
    ensure_dates(con, good["order_date"])

    keys_c = dict(con.execute("SELECT customer_id, customer_key FROM dim_customer"))
    keys_p = dict(con.execute("SELECT product_id, product_key FROM dim_product"))
    missing_cust = ~good["customer_id"].isin(keys_c)
    if missing_cust.any():
        rejected = pd.concat([rejected, good[missing_cust].assign(reason="customer not in master")])
        good = good[~missing_cust]

    good = good.assign(date_key=good["order_date"].dt.strftime("%Y%m%d").astype(int),
                       customer_key=good["customer_id"].map(keys_c),
                       product_key=good["product_id"].map(keys_p),
                       source_file=path.name)
    with con:  # one transaction per file: all or nothing
        con.execute("DELETE FROM fact_sales WHERE source_file = ?", (path.name,))
        con.execute("DELETE FROM rejected_rows WHERE file_name = ?", (path.name,))
        con.executemany(
            "INSERT INTO fact_sales VALUES(?,?,?,?,?,?,?,?,?,?)",
            good[["order_id", "line_no", "date_key", "customer_key", "product_key", "quantity",
                  "unit_price", "net_amount", "is_return", "source_file"]].itertuples(index=False, name=None))
        con.executemany("INSERT INTO rejected_rows VALUES(?,?,?,?)",
                        [(path.name, r.order_id, r.reason, r.raw_row) for r in rejected.itertuples()])
        con.execute("INSERT INTO etl_run_log(file_name,rows_read,rows_loaded,rows_rejected,finished_at) "
                    "VALUES(?,?,?,?,?)", (path.name, len(raw), len(good), len(rejected),
                                          datetime.now(timezone.utc).isoformat()))
        con.execute("INSERT INTO etl_watermark VALUES('orders',?,?) ON CONFLICT(source) DO UPDATE SET "
                    "last_file=excluded.last_file, loaded_at=excluded.loaded_at",
                    (path.name, datetime.now(timezone.utc).isoformat()))
    return {"file": path.name, "read": len(raw), "loaded": len(good), "rejected": len(rejected)}


def run(raw: Path, db: Path, full_refresh: bool = False) -> list[dict]:
    con = connect(db)
    load_dimensions(con, raw)
    wm = None if full_refresh else con.execute(
        "SELECT last_file FROM etl_watermark WHERE source='orders'").fetchone()
    files = sorted((raw / "orders").glob("orders_*.csv"))
    todo = [f for f in files if wm is None or f.name > wm[0]]
    log.info("%d order files found, %d new since watermark %s", len(files), len(todo), wm[0] if wm else None)
    results = [load_file(con, f) for f in todo]
    con.close()
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--db", default="data/warehouse.db")
    ap.add_argument("--full-refresh", action="store_true")
    a = ap.parse_args()
    res = run(Path(a.raw), Path(a.db), a.full_refresh)
    tot = {k: sum(r[k] for r in res) for k in ("read", "loaded", "rejected")}
    log.info("loaded %d files: %s", len(res), tot)
