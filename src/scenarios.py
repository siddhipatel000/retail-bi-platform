"""Turnaround planner: for every loss-making store, estimate what each realistic fix is worth,
whether the store can get back to profit, and whether to fix, grow or close it.

Levers (all conservative, based on what the store's peers already achieve):
  * Lease      - at renewal, bring occupancy cost down to the format median + 2 pts of sales
                 (at most a 40% rent cut).
  * Staffing   - stop scheduling hours above 115% of the labor standard (from the staffing review).
  * Waste/COGS - close half of the gap to the format's median COGS ratio.
If a store is still losing money after all three, we compute the sales increase it would need
to break even. If that is more than 15%, or its traffic is already falling more than 10% a year,
closing or relocating is recommended.
"""
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import ANALYSIS_YEAR, CHARTS, DB_PATH, REPORTS

plt.style.use("seaborn-v0_8-whitegrid")
VARIABLE_LABOR_SHARE = 0.5      # half of labor cost moves with sales volume
MAX_RENT_CUT = 0.40
BREAK_EVEN_LIMIT_PCT = 15


def store_pnl(con):
    """Absolute P&L lines per store for the analysis year."""
    q = f"""
    SELECT s.store_id, s.store_name, s.format, s.monthly_rent, s.monthly_utilities, s.monthly_other_opex,
           SUM(d.revenue) AS revenue, SUM(d.cogs) AS cogs, SUM(d.labor_cost) AS labor
    FROM daily_store_sales d JOIN stores s USING (store_id)
    WHERE d.date BETWEEN '{ANALYSIS_YEAR}-01-01' AND '{ANALYSIS_YEAR}-12-31'
    GROUP BY s.store_id"""
    p = pd.read_sql(q, con)
    p["rent"] = 12 * p.monthly_rent
    p["occupancy"] = 12 * (p.monthly_rent + p.monthly_utilities)
    p["other"] = 12 * p.monthly_other_opex
    p["profit"] = p.revenue - p.cogs - p.labor - p.occupancy - p.other
    return p.drop(columns=["monthly_rent", "monthly_utilities", "monthly_other_opex"])


def plan(p, staffing_review, traffic_yoy):
    ratio = lambda col: p[col] / p.revenue
    med_occ = ratio("occupancy").groupby(p.format).transform("median")
    med_cogs = ratio("cogs").groupby(p.format).transform("median")

    target_occ = (med_occ + 0.02) * p.revenue
    p["lease_saving"] = np.clip(p.occupancy - target_occ, 0, MAX_RENT_CUT * p.rent)
    p["staffing_saving"] = p.store_id.map(staffing_review.set_index("store_id").excess_labor_cost).fillna(0)
    p["waste_saving"] = np.clip(0.5 * (p.cogs - med_cogs * p.revenue), 0, None)
    p["profit_after_plan"] = p.profit + p.lease_saving + p.staffing_saving + p.waste_saving

    # contribution of one extra $ of sales after the plan
    cogs_after = (p.cogs - p.waste_saving) / p.revenue
    labor_after = (p.labor - p.staffing_saving) / p.revenue
    contribution = 1 - cogs_after - VARIABLE_LABOR_SHARE * labor_after
    p["sales_increase_to_break_even_pct"] = np.where(
        p.profit_after_plan < 0, 100 * -p.profit_after_plan / (contribution * p.revenue), 0.0)

    def decide(r):
        if r.profit >= 0:
            return ""
        if r.profit_after_plan >= 0:
            return "Fix: turnaround plan restores profit"
        if r.sales_increase_to_break_even_pct <= BREAK_EVEN_LIMIT_PCT and r.traffic_yoy_pct > -10:
            return "Fix + grow: also needs a sales push"
        return "Consider closing or relocating"
    p["traffic_yoy_pct"] = p.store_id.map(traffic_yoy)
    p["decision"] = p.apply(decide, axis=1)
    return p


def chart(losing):
    d = losing.sort_values("profit")
    names = d.store_name.str.replace(r" (Shop|Kitchen)", "", regex=True)
    y = np.arange(len(d))
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.barh(y - 0.2, d.profit / 1e3, height=0.4, color="#dc2626", label=f"{ANALYSIS_YEAR} profit")
    ax.barh(y + 0.2, d.profit_after_plan / 1e3, height=0.4, color="#2563eb", label="After turnaround plan")
    ax.set_yticks(y, names); ax.axvline(0, color="black", lw=0.8)
    ax.set(title="Loss-making stores: profit before and after the turnaround plan", xlabel="Net profit ($K)")
    ax.legend(); fig.tight_layout(); fig.savefig(CHARTS / "turnaround_plan.png", dpi=120); plt.close(fig)


def simulator_data(p):
    """Base P&L for every store, used by the dashboard's what-if simulator."""
    cols = ["store_id", "store_name", "format", "revenue", "cogs", "labor", "occupancy", "other"]
    return p[cols].round(0)


if __name__ == "__main__":
    con = sqlite3.connect(DB_PATH)
    staffing = pd.read_csv(REPORTS / "staffing_review_2025.csv")
    traffic = pd.read_csv(REPORTS / "store_pnl_2025.csv").set_index("store_id").traffic_yoy_pct
    p = plan(store_pnl(con), staffing, traffic)
    losing = p[p.profit < 0].copy()
    cols = ["store_id", "store_name", "format", "profit", "lease_saving", "staffing_saving", "waste_saving",
            "profit_after_plan", "sales_increase_to_break_even_pct", "traffic_yoy_pct", "decision"]
    losing[cols].round(1).sort_values("profit").to_csv(REPORTS / "turnaround_plan.csv", index=False)
    simulator_data(p).to_csv(REPORTS / "simulator_base_pnl.csv", index=False)
    chart(losing)

    pd.set_option("display.width", 220)
    print(losing[cols].round(0).sort_values("profit").to_string(index=False))
    print(f"\nTotal losses today: ${-losing.profit.sum():,.0f}; "
          f"remaining after plan: ${-losing.profit_after_plan.clip(upper=0).sum():,.0f}; "
          f"stores back in profit: {(losing.profit_after_plan >= 0).sum()} of {len(losing)}")
