"""Data-quality checks on the generated data warehouse."""
import pandas as pd


def test_row_counts(con):
    assert con.execute("SELECT COUNT(*) FROM stores").fetchone()[0] == 50
    assert con.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 20
    assert con.execute("SELECT COUNT(*) FROM daily_store_sales").fetchone()[0] > 30000


def test_one_row_per_store_per_day(con):
    dupes = con.execute("SELECT COUNT(*) FROM (SELECT date, store_id FROM daily_store_sales "
                        "GROUP BY 1, 2 HAVING COUNT(*) > 1)").fetchone()[0]
    assert dupes == 0


def test_no_negative_or_missing_values(con):
    d = pd.read_sql("SELECT * FROM daily_store_sales", con)
    numeric = d.drop(columns=["date"])
    assert not numeric.isna().any().any()
    assert (numeric >= 0).all().all()


def test_stores_closed_on_christmas(con):
    n = con.execute("SELECT COUNT(*) FROM daily_store_sales WHERE strftime('%m-%d', date) = '12-25'").fetchone()[0]
    assert n == 0


def test_every_fact_row_has_a_store(con):
    orphans = con.execute("SELECT COUNT(*) FROM daily_store_sales d LEFT JOIN stores s USING (store_id) "
                          "WHERE s.store_id IS NULL").fetchone()[0]
    assert orphans == 0


def test_cost_ratios_are_plausible(con):
    r = pd.read_sql("SELECT s.format, SUM(cogs) / SUM(revenue) AS cogs_ratio FROM daily_store_sales d "
                    "JOIN stores s USING (store_id) GROUP BY s.format", con).set_index("format").cogs_ratio
    assert 0.45 < r["Retail"] < 0.70
    assert 0.20 < r["Restaurant"] < 0.40
