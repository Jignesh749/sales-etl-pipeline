-- Warehouse schema: a small star schema for sales reporting.

CREATE TABLE IF NOT EXISTS etl_watermark (
    source      TEXT PRIMARY KEY,
    last_file   TEXT NOT NULL,
    loaded_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name       TEXT NOT NULL,
    rows_read       INTEGER NOT NULL,
    rows_loaded     INTEGER NOT NULL,
    rows_rejected   INTEGER NOT NULL,
    finished_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rejected_rows (
    file_name   TEXT NOT NULL,
    order_id    TEXT,
    reason      TEXT NOT NULL,
    raw_row     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_customer (
    customer_key  INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id   TEXT UNIQUE NOT NULL,
    name          TEXT,
    province      TEXT,
    city          TEXT,
    signup_date   TEXT
);

CREATE TABLE IF NOT EXISTS dim_product (
    product_key   INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id    TEXT UNIQUE NOT NULL,
    product_name  TEXT,
    category      TEXT,
    list_price    REAL
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_key      INTEGER PRIMARY KEY,      -- yyyymmdd
    full_date     TEXT UNIQUE NOT NULL,
    year          INTEGER,
    month         INTEGER,
    day_of_week   INTEGER,                  -- 0 = Monday
    is_weekend    INTEGER
);

CREATE TABLE IF NOT EXISTS fact_sales (
    order_id      TEXT NOT NULL,
    line_no       INTEGER NOT NULL,
    date_key      INTEGER NOT NULL REFERENCES dim_date(date_key),
    customer_key  INTEGER NOT NULL REFERENCES dim_customer(customer_key),
    product_key   INTEGER NOT NULL REFERENCES dim_product(product_key),
    quantity      INTEGER NOT NULL,
    unit_price    REAL NOT NULL,
    net_amount    REAL NOT NULL,
    is_return     INTEGER NOT NULL,
    source_file   TEXT NOT NULL,
    PRIMARY KEY (order_id, line_no)
);

CREATE INDEX IF NOT EXISTS ix_fact_date ON fact_sales(date_key);
CREATE INDEX IF NOT EXISTS ix_fact_customer ON fact_sales(customer_key);
