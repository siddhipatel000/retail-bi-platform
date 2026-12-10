# Retail & Restaurant Business Intelligence Platform

![CI](https://github.com/siddhipatel000/retail-bi-platform/actions/workflows/ci.yml/badge.svg)

An end-to-end analytics and forecasting project for a fictional chain of **50 locations** (30 retail shops, 20 restaurants), using two years of daily data (2024–2025).

Management's five questions, and the answers this project produces:

| Question | Answer (from the analysis) |
|---|---|
| **Which stores are losing money?** | **11 of 50** stores lost a combined **$3.4M** in 2025. Each is diagnosed automatically: high rent (4), falling traffic (2), overstaffing (3), high food waste (2). |
| **Which products sell the most?** | Snack Box, T-Shirt and Wireless Earbuds lead retail; Fries, Iced Coffee and Burgers lead restaurants. **Iced Coffee grew +30%**; Phone Chargers fell −10%. |
| **When will demand increase?** | Retail peaks in Nov–Dec (Black Friday is 2.3× a normal day); restaurants peak in summer and on Fri/Sat. Q1 2026 demand is forecast at **+3.3%** vs Q1 2025. |
| **How much staff should be scheduled?** | A weekly hours and headcount plan for every store for Q1 2026. In 2025, over-scheduling cost **$1.9M** in excess wages, mostly at 2 stores, while under-staffed days had **~25% longer waits**. |
| **How do we turn the losing stores around?** | A turnaround plan prices three fixes per store: lease renegotiation, staffing to standard and waste reduction. **5 of 11** losing stores get back to profit and losses fall from $3.4M to $0.9M. 4 also need a sales push, and 2 with fast-falling traffic should be considered for closing. A **what-if simulator** lets you test your own plan for any store. |
| **Which locations need operational improvements?** | **10 stores** flagged by an operations scorecard (satisfaction, wait time, waste, labor productivity, margin). |

## Interactive dashboard

`output/dashboard.html` is a single self-contained file: download it and open it in any browser. It has KPI cards, a profit chart, product rankings, a per-store forecast you can switch with a dropdown menu, the staffing plan and the operations scorecard.

![Profit by store](output/charts/profit_by_store.png)
![Turnaround plan](output/charts/turnaround_plan.png)
![Demand forecast](output/charts/demand_forecast.png)

## Technologies

| Technology | What it demonstrates |
|---|---|
| **Python (pandas, NumPy)** | Data generation, cleaning, aggregation, P&L modelling |
| **SQL (SQLite)** | Star-schema design (`sql/schema.sql`), KPI queries with CTEs, window functions and conditional aggregation (`sql/kpi_queries.sql`) |
| **pytest + GitHub Actions** | Automated data-quality and business-logic tests, run on every push |
| **scikit-learn** | Demand forecasting: per-store trend + seasonality regression vs. a global gradient-boosting model, picked by back-testing |
| **Statistics** | Seasonality, holiday effects, z-score benchmarking, forecast accuracy (WAPE, MAPE, bias) |
| **Matplotlib / Plotly** | Static report charts and an interactive HTML dashboard |
| **Operations analytics** | Labor-standard staffing model, coverage analysis, root-cause diagnosis of losses |

## How it works

```
generate_data.py  ->  data/raw/*.csv           synthetic but realistic chain data
build_db.py       ->  data/bi.db + sql_results  loads SQLite, runs the SQL KPI queries
analysis.py       ->  reports + charts          P&L & root cause, products, demand, ops scorecard
forecast.py       ->  Q1 2026 daily forecast    back-tests 3 models on Q4 2025, uses the best
staffing.py       ->  staffing plan             2025 staffing review + Q1 2026 recommended hours
scenarios.py      ->  turnaround plan           savings per fix, break-even sales, fix / grow / close
dashboard.py      ->  output/dashboard.html     interactive dashboard + what-if simulator
```

**Finding why a store loses money:** each store's cost ratios (COGS, labor, occupancy, overhead as % of sales) are compared with the median store of the same format. The largest gap is the main issue, unless traffic fell more than 10% year over year, in which case falling sales is the root cause. Each issue maps to a recommended action.

**Forecasting:** models are trained on data up to Sep 2025 and tested on Q4 2025, the hardest quarter because of the holidays:

| Model | WAPE |
|---|---|
| Regression (trend + weekday + month + holidays), per store | **7.2%** |
| Gradient boosting, one global model | 7.7% |
| Seasonal naive (same day last year): the baseline | 12.1% |

The winning model cuts forecast error by about 40% compared with copying last year.

**Turnaround plan:** for each loss-making store the plan estimates three fixes, each benchmarked against peer stores:
- **Lease:** bring occupancy cost down to the format median + 2 points of sales at renewal, with rent cut by at most 40%.
- **Staffing:** remove hours scheduled above 115% of the labor standard.
- **Waste:** close half of the gap to the median COGS ratio.

If a store still loses money after all three, the plan calculates the sales increase it needs to break even. When that is more than 15%, or traffic is already falling more than 10% a year, it recommends considering closure or relocation.

**What-if simulator:** in the dashboard, pick any store and move the sliders for traffic, prices, rent, staff hours and product cost or waste. The full P&L updates live and shows whether the store is profitable.

**Staffing:** recommended hours = forecast transactions ÷ labor standard (retail 4 / restaurant 2.5 transactions per labor hour), with a minimum crew always on the floor. Plans are rolled up to weekly hours, FTEs and labor budget.

## Run it yourself

```bash
pip install -r requirements.txt
python src/run_all.py
```

## Tests and CI

`tests/` holds 12 automated checks:
- **Data quality:** unique keys, no negative or missing values, every sale linked to a store, realistic cost ratios.
- **Business logic:** SQL and Python profit agree for every store, every losing store gets a diagnosis, the forecast beats the naive baseline, staffing never drops below the minimum crew, and the turnaround plan never makes profit worse.

GitHub Actions (`.github/workflows/ci.yml`) runs the whole pipeline and the tests on every push.

```bash
pip install pytest
pytest -v
```

Everything in `data/` and `output/` is regenerated in about 30 seconds.

## Project structure

```
data/raw/            stores, products, daily store sales, monthly product sales (CSV)
sql/                 schema.sql, kpi_queries.sql
src/                 pipeline scripts (see above), config.py holds all business assumptions
tests/               automated data-quality and business-logic tests (pytest)
.github/workflows/   CI: runs pipeline + tests on every push
output/charts/       PNG charts
output/reports/      CSV reports (P&L, losing stores, forecast, staffing plan, scorecard...)
output/sql_results/  results of each SQL query
output/dashboard.html
```

*All data is synthetic, generated by `src/generate_data.py`, with a fixed random seed so results are reproducible.*
