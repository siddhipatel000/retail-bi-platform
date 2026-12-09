"""Staffing: how well did we schedule in 2025, and how many hours should we schedule in Q1 2026?

Required hours = max(forecast transactions / labor standard, minimum floor coverage).
"""
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import (ANALYSIS_YEAR, CHARTS, DB_PATH, HOURS_PER_FTE_WEEK, LABOR_STANDARDS,
                    REPORTS)

plt.style.use("seaborn-v0_8-whitegrid")


def required_hours(transactions, fmt):
    std = pd.DataFrame(LABOR_STANDARDS).T.loc[fmt]
    floor = (std.min_staff * std.open_hours).to_numpy()
    return np.maximum(transactions / std.tx_per_labor_hour.to_numpy(), floor)


def historical_review(daily, stores):
    d = daily[daily.date.dt.year == ANALYSIS_YEAR].merge(stores, on="store_id")
    d["needed_hours"] = required_hours(d.transactions.to_numpy(), d.format)
    d["coverage"] = d.staff_hours / d.needed_hours
    d["excess_cost"] = np.maximum(d.staff_hours - 1.15 * d.needed_hours, 0) * d.hourly_wage
    d["status"] = pd.cut(d.coverage, [0, 0.9, 1.15, np.inf], labels=["Understaffed", "Right-sized", "Overstaffed"])

    review = d.groupby(["store_id", "store_name", "format"]).agg(
        avg_coverage=("coverage", "mean"),
        pct_days_understaffed=("status", lambda s: 100 * (s == "Understaffed").mean()),
        pct_days_overstaffed=("status", lambda s: 100 * (s == "Overstaffed").mean()),
        excess_labor_cost=("excess_cost", "sum"),
        avg_wait_minutes=("avg_wait_minutes", "mean")).round(2).reset_index()
    review = review.sort_values("excess_labor_cost", ascending=False)
    review.to_csv(REPORTS / "staffing_review_2025.csv", index=False)

    # Wait time by staffing status: the cost of under-staffing to customers
    wait = d.groupby(["format", "status"], observed=True).avg_wait_minutes.mean().unstack()
    wait.round(1).to_csv(REPORTS / "wait_time_by_staffing_status.csv")
    fig, ax = plt.subplots(figsize=(7, 4))
    wait.T.plot.bar(ax=ax, color=["#2563eb", "#f59e0b"], rot=0)
    ax.set(title="Average customer wait by staffing level (2025)", ylabel="Wait (minutes)", xlabel="")
    fig.tight_layout(); fig.savefig(CHARTS / "wait_by_staffing.png", dpi=120); plt.close(fig)
    return review, wait


def staffing_plan(forecast, stores):
    f = forecast.merge(stores[["store_id", "store_name", "hourly_wage"]], on="store_id")
    f["recommended_hours"] = np.ceil(required_hours(f.forecast_transactions.to_numpy(), f.format) * 2) / 2
    f["weekday"] = f.date.dt.day_name()
    f["week_start"] = f.date.dt.to_period("W-SUN").dt.start_time.dt.date
    weekly = f.groupby(["store_id", "store_name", "format", "week_start"]).agg(
        forecast_transactions=("forecast_transactions", "sum"),
        recommended_hours=("recommended_hours", "sum")).reset_index()
    wage = stores.set_index("store_id").hourly_wage
    weekly["labor_budget"] = (weekly.recommended_hours * weekly.store_id.map(wage)).round(0)
    weekly["recommended_fte"] = (weekly.recommended_hours / HOURS_PER_FTE_WEEK).round(1)
    weekly.to_csv(REPORTS / "staffing_plan_weekly_q1_2026.csv", index=False)

    by_day = f.pivot_table(index=["store_id", "store_name"], columns="weekday",
                           values="recommended_hours", aggfunc="mean").round(0)
    by_day = by_day[["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]]
    by_day.to_csv(REPORTS / "staffing_hours_by_weekday_q1_2026.csv")
    return weekly, f


def savings_estimate(daily, plan_daily):
    """Compare recommended Q1 2026 hours with what each store scheduled in Q1 2025."""
    q1 = daily[(daily.date >= "2025-01-01") & (daily.date <= "2025-03-31")]
    past = q1.groupby("store_id").agg(hours_q1_2025=("staff_hours", "sum"), cost_q1_2025=("labor_cost", "sum"))
    plan = plan_daily.groupby("store_id").agg(hours_q1_2026=("recommended_hours", "sum"))
    plan["cost_q1_2026"] = plan.hours_q1_2026 * plan_daily.groupby("store_id").hourly_wage.first()
    s = past.join(plan)
    s["hours_change_pct"] = (100 * (s.hours_q1_2026 / s.hours_q1_2025 - 1)).round(1)
    s["labor_cost_change"] = (s.cost_q1_2026 - s.cost_q1_2025).round(0)
    s.round(0).reset_index().to_csv(REPORTS / "staffing_change_vs_last_year.csv", index=False)
    return s


if __name__ == "__main__":
    con = sqlite3.connect(DB_PATH)
    daily = pd.read_sql("SELECT * FROM daily_store_sales", con, parse_dates=["date"])
    stores = pd.read_sql("SELECT * FROM stores", con)
    forecast = pd.read_csv(REPORTS / "demand_forecast_daily_q1_2026.csv", parse_dates=["date"])

    review, wait = historical_review(daily, stores)
    weekly, plan_daily = staffing_plan(forecast, stores)
    change = savings_estimate(daily, plan_daily)

    print("Average wait (minutes) by staffing status, 2025:")
    print(wait.round(1).to_string())
    print("\nMost overstaffed stores (excess labor cost 2025):")
    print(review.head(5)[["store_name", "avg_coverage", "pct_days_overstaffed", "excess_labor_cost"]].to_string(index=False))
    print("\nMost understaffed stores:")
    print(review.sort_values("pct_days_understaffed", ascending=False).head(5)[
        ["store_name", "avg_coverage", "pct_days_understaffed", "avg_wait_minutes"]].to_string(index=False))
    print(f"\nQ1 2026 plan: {weekly.recommended_hours.sum():,.0f} hours chain-wide "
          f"(labor cost change vs Q1 2025: ${change.labor_cost_change.sum():+,.0f})")
