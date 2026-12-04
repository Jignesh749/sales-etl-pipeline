"""Generate raw daily order extracts with realistic data-quality problems.

The files imitate what a point-of-sale system exports each day: one CSV per day,
plus customer and product master files. Problems are injected on purpose so the
pipeline has something real to clean: duplicate rows, missing customer ids,
prices stored as text with currency symbols, mixed date formats, negative
quantities (returns) and orders that point at unknown products.
"""
from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

PROVINCES = ["ON", "QC", "BC", "AB", "MB", "NS"]
CITIES = {"ON": ["Toronto", "Ottawa", "Mississauga", "Hamilton"], "QC": ["Montreal", "Quebec City"],
          "BC": ["Vancouver", "Victoria"], "AB": ["Calgary", "Edmonton"], "MB": ["Winnipeg"], "NS": ["Halifax"]}
CATEGORIES = {"Electronics": (40, 900), "Home": (8, 250), "Clothing": (10, 180), "Grocery": (2, 40), "Sports": (15, 400)}


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def generate(out: Path, days: int = 60, start: date = date(2026, 9, 1), seed: int = 7) -> None:
    rnd = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    (out / "orders").mkdir(exist_ok=True)

    customers = []
    for cid in range(1, 801):
        prov = rnd.choice(PROVINCES)
        customers.append([f"C{cid:05d}", f"Customer {cid}", prov, rnd.choice(CITIES[prov]),
                          (start - timedelta(days=rnd.randint(0, 900))).isoformat()])
    write_csv(out / "customers.csv", ["customer_id", "name", "province", "city", "signup_date"], customers)

    products = []
    for pid in range(1, 151):
        cat = rnd.choice(list(CATEGORIES))
        lo, hi = CATEGORIES[cat]
        products.append([f"P{pid:04d}", f"{cat} item {pid}", cat, round(rnd.uniform(lo, hi), 2)])
    write_csv(out / "products.csv", ["product_id", "product_name", "category", "list_price"], products)

    order_no = 100000
    for d in range(days):
        day = start + timedelta(days=d)
        rows = []
        n_orders = rnd.randint(90, 160) + (40 if day.weekday() >= 5 else 0)
        for _ in range(n_orders):
            order_no += 1
            cust = rnd.choice(customers)[0]
            for _line in range(rnd.randint(1, 4)):
                prod = rnd.choice(products)
                qty = rnd.choice([1, 1, 1, 2, 2, 3])
                price = round(prod[3] * rnd.uniform(0.85, 1.0), 2)
                price_txt = f"${price:,.2f}" if rnd.random() < 0.15 else f"{price:.2f}"
                day_txt = day.strftime("%d/%m/%Y") if rnd.random() < 0.1 else day.isoformat()
                row = [f"O{order_no}", day_txt, cust, prod[0], qty, price_txt]
                if rnd.random() < 0.01:
                    row[2] = ""                      # missing customer
                if rnd.random() < 0.005:
                    row[3] = "P9999"                 # unknown product
                if rnd.random() < 0.02:
                    row[4] = -row[4]                 # return line
                rows.append(row)
                if rnd.random() < 0.01:
                    rows.append(list(row))           # exact duplicate
        write_csv(out / "orders" / f"orders_{day.isoformat()}.csv",
                  ["order_id", "order_date", "customer_id", "product_id", "quantity", "unit_price"], rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="data/raw")
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    generate(Path(a.out), days=a.days, seed=a.seed)
    print(f"wrote raw extracts to {a.out}")
