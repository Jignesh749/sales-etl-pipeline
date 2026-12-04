import sqlite3

import pandas as pd

from etl.generate_data import generate
from etl.pipeline import clean_orders, parse_date, parse_price, run
from etl.quality import run_checks


def test_parse_price_handles_currency_text():
    out = parse_price(pd.Series(["$1,234.50", "12.00", "abc"]))
    assert out.iloc[0] == 1234.50 and out.iloc[1] == 12.0 and pd.isna(out.iloc[2])


def test_parse_date_handles_two_formats():
    out = parse_date(pd.Series(["2026-09-03", "03/09/2026", "bad"]))
    assert out.iloc[0] == out.iloc[1] and pd.isna(out.iloc[2])


def test_clean_orders_rejects_and_dedupes():
    raw = pd.DataFrame({
        "order_id": ["O1", "O1", "O2", "O3", "O4"],
        "order_date": ["2026-09-01"] * 5,
        "customer_id": ["C1", "C1", None, "C3", "C4"],
        "product_id": ["P1", "P1", "P1", "P9", "P1"],
        "quantity": ["2", "2", "1", "1", "-1"],
        "unit_price": ["10.00", "10.00", "5", "5", "$7.50"],
    })
    good, rej = clean_orders(raw, {"P1"})
    assert len(good) == 2                                   # duplicate dropped, two rejects
    assert set(rej["reason"]) == {"missing customer_id", "unknown product_id"}
    assert good.loc[good["order_id"] == "O4", "is_return"].item() == 1


def test_incremental_and_idempotent(tmp_path):
    raw, db = tmp_path / "raw", tmp_path / "wh.db"
    generate(raw, days=5)
    first = run(raw, db)
    assert len(first) == 5
    assert run(raw, db) == []                               # nothing new after watermark
    n1 = sqlite3.connect(db).execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0]
    run(raw, db, full_refresh=True)                         # reload everything
    n2 = sqlite3.connect(db).execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0]
    assert n1 == n2 > 0
    assert (run_checks(db)["status"] == "PASS").all()
