"""Shared paths and business assumptions."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "bi.db"
SQL_DIR = ROOT / "sql"
OUT = ROOT / "output"
CHARTS = OUT / "charts"
REPORTS = OUT / "reports"
SQL_RESULTS = OUT / "sql_results"

HISTORY_START, HISTORY_END = "2024-01-01", "2025-12-31"
BACKTEST_CUTOFF = "2025-09-30"          # train <= cutoff, test = Q4 2025
FORECAST_START, FORECAST_END = "2026-01-01", "2026-03-31"
ANALYSIS_YEAR = 2025

# Labor standards: how many transactions one staff member can serve per hour,
# store opening hours, and the minimum number of people on the floor.
LABOR_STANDARDS = {
    "Retail":     {"tx_per_labor_hour": 4.0, "open_hours": 12, "min_staff": 2},
    "Restaurant": {"tx_per_labor_hour": 2.5, "open_hours": 13, "min_staff": 3},
}
HOURS_PER_FTE_WEEK = 32

for p in (RAW, CHARTS, REPORTS, SQL_RESULTS):
    p.mkdir(parents=True, exist_ok=True)
