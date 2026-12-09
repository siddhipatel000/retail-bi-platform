"""Load the raw CSVs into a SQLite database and run the KPI queries in sql/kpi_queries.sql."""
import re
import sqlite3

import pandas as pd

from config import DB_PATH, LABOR_STANDARDS, RAW, SQL_DIR, SQL_RESULTS


def build():
    con = sqlite3.connect(DB_PATH)
    con.executescript((SQL_DIR / "schema.sql").read_text())
    for table in ["stores", "products", "daily_store_sales", "monthly_product_sales"]:
        pd.read_csv(RAW / f"{table}.csv").to_sql(table, con, if_exists="append", index=False)
    pd.DataFrame([{"format": k, **v} for k, v in LABOR_STANDARDS.items()]).to_sql(
        "labor_standards", con, if_exists="append", index=False)
    con.commit()
    return con


def run_queries(con):
    text = (SQL_DIR / "kpi_queries.sql").read_text()
    results = {}
    for name, body in re.findall(r"-- name: (\w+)\n(.*?)(?=-- name:|\Z)", text, flags=re.S):
        df = pd.read_sql(body.strip().rstrip(";"), con)
        df.to_csv(SQL_RESULTS / f"{name}.csv", index=False)
        results[name] = df
        print(f"{name}: {len(df)} rows")
    return results


if __name__ == "__main__":
    con = build()
    for t in ["stores", "products", "daily_store_sales", "monthly_product_sales"]:
        print(t, con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
    res = run_queries(con)
    pnl = res["store_pnl_2025"]
    print("\nStores losing money in 2025:")
    print(pnl[pnl.net_profit < 0][["store_name", "revenue", "net_profit", "net_margin_pct"]].to_string(index=False))
