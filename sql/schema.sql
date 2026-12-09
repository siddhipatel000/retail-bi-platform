-- Star schema: two dimensions (stores, products) and three fact tables.
DROP TABLE IF EXISTS stores;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS daily_store_sales;
DROP TABLE IF EXISTS monthly_product_sales;
DROP TABLE IF EXISTS labor_standards;

CREATE TABLE stores (
    store_id          INTEGER PRIMARY KEY,
    store_name        TEXT NOT NULL,
    city              TEXT,
    region            TEXT,
    format            TEXT CHECK (format IN ('Retail', 'Restaurant')),
    size_sqft         INTEGER,
    open_date         DATE,
    monthly_rent      REAL,
    monthly_utilities REAL,
    monthly_other_opex REAL,
    hourly_wage       REAL
);

CREATE TABLE products (
    product_id   INTEGER PRIMARY KEY,
    product_name TEXT NOT NULL,
    category     TEXT,
    format       TEXT,
    unit_price   REAL,
    unit_cost    REAL
);

CREATE TABLE daily_store_sales (
    date                  DATE    NOT NULL,
    store_id              INTEGER NOT NULL REFERENCES stores(store_id),
    transactions          INTEGER,
    revenue               REAL,
    cogs                  REAL,
    staff_hours           REAL,
    labor_cost            REAL,
    avg_wait_minutes      REAL,
    customer_satisfaction REAL,
    waste_pct             REAL,
    PRIMARY KEY (date, store_id)
);

CREATE TABLE monthly_product_sales (
    month      TEXT    NOT NULL,          -- YYYY-MM
    store_id   INTEGER NOT NULL REFERENCES stores(store_id),
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    units      INTEGER,
    revenue    REAL,
    PRIMARY KEY (month, store_id, product_id)
);

CREATE TABLE labor_standards (
    format            TEXT PRIMARY KEY,
    tx_per_labor_hour REAL,
    open_hours        REAL,
    min_staff         INTEGER
);

CREATE INDEX idx_daily_store ON daily_store_sales(store_id, date);
