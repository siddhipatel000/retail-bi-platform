"""Checks that the analysis, forecast, staffing and turnaround outputs are consistent."""
import numpy as np
import pandas as pd

from config import LABOR_STANDARDS, SQL_DIR
from staffing import required_hours


def test_sql_and_python_profit_agree(con, report):
    """The SQL P&L query and the pandas P&L must give the same net profit for every store."""
    query = (SQL_DIR / "kpi_queries.sql").read_text().split("-- name: store_pnl_2025")[1].split("-- name:")[0]
    sql = pd.read_sql(query.strip().rstrip(";"), con)
    py = report("store_pnl_2025.csv")
    m = sql.merge(py, on="store_id", suffixes=("_sql", "_py"))
    assert len(m) == 50
    assert np.allclose(m.net_profit_sql, m.net_profit_py, atol=1)


def test_every_losing_store_has_a_diagnosis(report):
    losing = report("losing_stores.csv")
    assert len(losing) > 0
    assert losing.main_issue.notna().all() and (losing.main_issue != "").all()


def test_forecast_beats_naive_baseline(report):
    bt = report("forecast_backtest.csv").set_index("model")
    best = bt["WAPE %"].min()
    assert best < bt.loc["Seasonal naive", "WAPE %"]
    assert best < 15


def test_forecast_covers_q1_for_every_store(report):
    fc = report("demand_forecast_daily_q1_2026.csv")
    assert fc.store_id.nunique() == 50
    assert fc.date.min() == "2026-01-01" and fc.date.max() == "2026-03-31"
    assert (fc.forecast_transactions > 0).all()


def test_required_hours_never_below_minimum_crew():
    for fmt, std in LABOR_STANDARDS.items():
        floor = std["min_staff"] * std["open_hours"]
        hrs = required_hours(np.array([0, 10, 5000]), pd.Series([fmt] * 3))
        assert (hrs >= floor).all()
        assert hrs[2] == 5000 / std["tx_per_labor_hour"]


def test_turnaround_plan_never_makes_profit_worse(report):
    tp = report("turnaround_plan.csv")
    assert (tp.profit_after_plan >= tp.profit - 1).all()
    savings = tp[["lease_saving", "staffing_saving", "waste_saving"]]
    assert (savings >= 0).all().all()
    assert set(tp.decision) <= {"Fix: turnaround plan restores profit", "Fix + grow: also needs a sales push",
                                "Consider closing or relocating"}
