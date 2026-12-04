# Sales ETL Pipeline (Python + SQL)

An incremental ETL pipeline that turns messy daily point-of-sale CSV extracts into a clean
**star schema** (SQLite), with **data-quality checks**, a **reject log**, **run auditing** and
**SQL reports**. It is built the way a production batch job should behave: incremental by
watermark, safe to re-run (idempotent), one transaction per file, and tested in CI.

## What it does

```
data/raw/orders/orders_YYYY-MM-DD.csv  ─┐
data/raw/customers.csv                 ─┼─► extract ─► clean & validate ─► load (SQLite star schema)
data/raw/products.csv                  ─┘                      │                    │
                                                         rejected_rows        etl_run_log / watermark
                                                                                    │
                                                    data-quality checks ◄───────────┤
                                                    SQL reports (window functions) ◄┘
```

| Step | Details |
|---|---|
| Extract | Reads one CSV per day; only files newer than the stored **watermark** are processed |
| Clean | Drops exact duplicates; parses prices stored as text (`$1,234.50`); handles two date formats; flags returns (negative quantity) |
| Validate | Rejects rows with missing customer, unknown product, bad date, price or quantity, and stores each with a reason |
| Load | Upserts `dim_customer` / `dim_product`, builds `dim_date`, writes `fact_sales` in one transaction per file (re-loading a file replaces its rows) |
| Audit | `etl_run_log` records rows read / loaded / rejected per file |
| Quality | 8 SQL checks: null keys, orphan keys, duplicate lines, amount arithmetic, run-log reconciliation; non-zero exit on failure |
| Report | Monthly revenue by category, province summary, weekend vs weekday, return rate, top customers with running total (window functions) |

## Results on the sample data (60 days)

* 20,347 raw rows read → **19,797 loaded**, **340 rejected** (232 missing customer, 108 unknown product), 210 duplicates removed
* All 8 data-quality checks pass
* Weekend days bring **18% more revenue per day** than weekdays ($101.6K vs $85.9K)
* Electronics is the largest category (~$1.3–1.4M per month); Sports has the highest return-line rate (2.25%)

The sample extracts are **synthetic**, produced by `etl/generate_data.py` with a fixed seed, so
anyone can reproduce the numbers. Data problems are injected on purpose to exercise the cleaning
and validation logic.

## Run it

```bash
pip install -r requirements.txt
make run        # generate data -> load -> quality checks -> reports
make test       # unit + integration tests (pytest)
```

or with Docker:

```bash
docker build -t sales-etl . && docker run --rm sales-etl
```

Re-running `python -m etl.pipeline` loads nothing new (watermark). `--full-refresh` reloads every
file and produces exactly the same row counts.

## Project layout

```
etl/generate_data.py   synthetic raw extracts with data-quality problems
etl/pipeline.py        incremental extract / clean / validate / load
etl/quality.py         post-load data-quality checks
etl/report.py          runs the named queries in sql/reports.sql
sql/schema.sql         star schema, audit and reject tables
sql/reports.sql        reporting queries (CTEs, window functions)
tests/                 pytest: parsing, rejection rules, incremental + idempotent loads
.github/workflows/     CI: tests + an end-to-end pipeline run
```

## Tech

Python, pandas, SQL (SQLite), pytest, Docker, GitHub Actions.
