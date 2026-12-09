"""Business analysis: store profitability (with root-cause), products, demand patterns
and an operations scorecard. Reads from the SQLite database built by build_db.py."""
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import ANALYSIS_YEAR, CHARTS, DB_PATH, REPORTS

plt.style.use("seaborn-v0_8-whitegrid")
BLUE, RED, GREY, ORANGE = "#2563eb", "#dc2626", "#9ca3af", "#f59e0b"

RECOMMENDATION = {
    "Falling sales": "Investigate local competition; run traffic-driving promotions; review store's future if decline continues.",
    "High rent / occupancy": "Renegotiate lease at renewal, sublet unused space, or relocate to a smaller site.",
    "High COGS / waste": "Tighten inventory ordering and prep forecasts; audit waste and shrink weekly.",
    "Overstaffing": "Schedule staff to forecast demand (see staffing plan); cut idle hours on slow days.",
    "High overhead": "Review local marketing, repairs and admin spend against chain benchmarks.",
}


def load():
    con = sqlite3.connect(DB_PATH)
    daily = pd.read_sql("SELECT * FROM daily_store_sales", con, parse_dates=["date"])
    stores = pd.read_sql("SELECT * FROM stores", con)
    products = pd.read_sql("SELECT * FROM products", con)
    psales = pd.read_sql("SELECT * FROM monthly_product_sales", con)
    return daily, stores, products, psales


# ---------------------------------------------------------------- profitability
def store_pnl(daily, stores):
    yr = daily[daily.date.dt.year == ANALYSIS_YEAR]
    prev = daily[daily.date.dt.year == ANALYSIS_YEAR - 1]
    agg = yr.groupby("store_id")[["revenue", "cogs", "labor_cost", "transactions"]].sum()
    agg["tx_prev"] = prev.groupby("store_id")["transactions"].sum()
    p = stores.set_index("store_id").join(agg)
    p["occupancy_cost"] = 12 * (p.monthly_rent + p.monthly_utilities)
    p["other_opex"] = 12 * p.monthly_other_opex
    p["net_profit"] = p.revenue - p.cogs - p.labor_cost - p.occupancy_cost - p.other_opex
    p["net_margin_pct"] = 100 * p.net_profit / p.revenue
    for c in ["cogs", "labor_cost", "occupancy_cost", "other_opex"]:
        p[f"{c}_pct"] = 100 * p[c] / p.revenue
    p["traffic_yoy_pct"] = 100 * (p.transactions / p.tx_prev - 1)

    # Root cause: compare each cost ratio with the median store of the same format.
    gaps = {"High COGS / waste": "cogs_pct", "Overstaffing": "labor_cost_pct",
            "High rent / occupancy": "occupancy_cost_pct", "High overhead": "other_opex_pct"}
    med = p.groupby("format")[list(gaps.values())].transform("median")
    drivers = []
    for sid, row in p.iterrows():
        if row.traffic_yoy_pct < -10:
            drivers.append(("Falling sales", f"traffic {row.traffic_yoy_pct:.0f}% vs last year"))
            continue
        gap = {k: row[c] - med.loc[sid, c] for k, c in gaps.items()}
        k = max(gap, key=gap.get)
        drivers.append((k, f"{gaps[k].replace('_pct', '').replace('_', ' ')} "
                           f"{gap[k]:+.1f} pts of sales vs typical {row.format.lower()}"))
    p["main_issue"], p["evidence"] = zip(*drivers)
    p["recommendation"] = p.main_issue.map(RECOMMENDATION)
    p.loc[p.net_profit >= 0, ["main_issue", "evidence", "recommendation"]] = ""
    p = p.reset_index().sort_values("net_profit")
    cols = ["store_id", "store_name", "format", "region", "revenue", "net_profit", "net_margin_pct",
            "cogs_pct", "labor_cost_pct", "occupancy_cost_pct", "other_opex_pct", "traffic_yoy_pct",
            "main_issue", "evidence", "recommendation"]
    p = p[cols].round(1)
    p.to_csv(REPORTS / "store_pnl_2025.csv", index=False)
    p[p.net_profit < 0].to_csv(REPORTS / "losing_stores.csv", index=False)

    fig, ax = plt.subplots(figsize=(12, 5))
    colors = np.where(p.net_profit < 0, RED, BLUE)
    ax.bar(p.store_name.str.replace(r" (Shop|Kitchen)", "", regex=True), p.net_profit / 1e3, color=colors)
    ax.axhline(0, color="black", lw=0.8)
    ax.set(title=f"Net profit by store, {ANALYSIS_YEAR} (red = losing money)", ylabel="Net profit ($K)")
    ax.tick_params(axis="x", rotation=90, labelsize=7)
    fig.tight_layout(); fig.savefig(CHARTS / "profit_by_store.png", dpi=120); plt.close(fig)
    return p


# ---------------------------------------------------------------- products
def product_analysis(products, psales):
    ps = psales.merge(products, on="product_id")
    ps["year"] = ps.month.str[:4].astype(int)
    ps["gross_profit"] = ps.units * (ps.unit_price - ps.unit_cost)
    by = ps.pivot_table(index=["product_name", "category", "format"], columns="year",
                        values=["units", "revenue", "gross_profit"], aggfunc="sum")
    out = pd.DataFrame({
        "units": by[("units", ANALYSIS_YEAR)], "revenue": by[("revenue", ANALYSIS_YEAR)],
        "gross_profit": by[("gross_profit", ANALYSIS_YEAR)],
        "yoy_growth_pct": 100 * (by[("revenue", ANALYSIS_YEAR)] / by[("revenue", ANALYSIS_YEAR - 1)] - 1),
    }).reset_index()
    out["margin_pct"] = 100 * out.gross_profit / out.revenue
    out = out.sort_values(["format", "revenue"], ascending=[True, False]).round(1)
    out.to_csv(REPORTS / "product_performance_2025.csv", index=False)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for ax, fmt in zip(axes, ["Retail", "Restaurant"]):
        d = out[out.format == fmt].sort_values("revenue")
        ax.barh(d.product_name, d.revenue / 1e6, color=BLUE)
        ax.set(title=f"{fmt}: revenue by product, {ANALYSIS_YEAR}", xlabel="Revenue ($M)")
    fig.tight_layout(); fig.savefig(CHARTS / "top_products.png", dpi=120); plt.close(fig)
    return out


# ---------------------------------------------------------------- demand patterns
def demand_patterns(daily, stores):
    d = daily.merge(stores[["store_id", "format"]], on="store_id")
    monthly = (d.groupby([d.date.dt.to_period("M"), "format"])
                 .agg(transactions=("transactions", "sum"), stores=("store_id", "nunique")))
    monthly["tx_per_store"] = monthly.transactions / monthly.stores
    m = monthly.tx_per_store.unstack()
    fig, ax = plt.subplots(figsize=(11, 4))
    for fmt, c in [("Retail", BLUE), ("Restaurant", ORANGE)]:
        ax.plot(m.index.astype(str), m[fmt], marker="o", label=fmt, color=c)
    ax.set(title="Monthly transactions per store", ylabel="Transactions")
    ax.tick_params(axis="x", rotation=60); ax.legend()
    fig.tight_layout(); fig.savefig(CHARTS / "monthly_demand.png", dpi=120); plt.close(fig)

    d25 = d[d.date.dt.year == ANALYSIS_YEAR]
    heat = d25.groupby(["format", d25.date.dt.month, d25.date.dt.dayofweek]).transactions.mean()
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    for ax, fmt in zip(axes, ["Retail", "Restaurant"]):
        h = heat[fmt].unstack()
        im = ax.imshow(h.values, aspect="auto", cmap="Blues")
        ax.set(title=f"{fmt}: avg daily transactions", xticks=range(7), xticklabels=days,
               yticks=range(12), yticklabels=pd.date_range("2025-01-01", periods=12, freq="MS").strftime("%b"))
        ax.grid(False); fig.colorbar(im, ax=ax)
    fig.tight_layout(); fig.savefig(CHARTS / "demand_heatmap.png", dpi=120); plt.close(fig)
    m.round(0).to_csv(REPORTS / "monthly_demand_per_store.csv")
    return m


# ---------------------------------------------------------------- operations scorecard
def ops_scorecard(daily, stores, pnl):
    d = daily[daily.date.dt.year == ANALYSIS_YEAR].groupby("store_id").agg(
        csat=("customer_satisfaction", "mean"), wait_min=("avg_wait_minutes", "mean"),
        waste_pct=("waste_pct", "mean"), revenue=("revenue", "sum"), staff_hours=("staff_hours", "sum"))
    s = stores.set_index("store_id")[["store_name", "format", "region", "size_sqft"]].join(d)
    s["sales_per_labor_hour"] = s.revenue / s.staff_hours
    s["sales_per_sqft"] = s.revenue / s.size_sqft
    s = s.join(pnl.set_index("store_id")[["net_margin_pct"]])

    # z-scores within format; sign so that higher = better
    metrics = {"csat": 1, "wait_min": -1, "waste_pct": -1, "sales_per_labor_hour": 1, "net_margin_pct": 1}
    z = pd.DataFrame({m: sign * s.groupby("format")[m].transform(lambda x: (x - x.mean()) / x.std())
                      for m, sign in metrics.items()})
    s["ops_score"] = (50 + 10 * z.mean(axis=1)).round(0)   # 50 = average store
    labels = {"csat": "low satisfaction", "wait_min": "long waits", "waste_pct": "high waste/shrink",
              "sales_per_labor_hour": "low labor productivity", "net_margin_pct": "weak margin"}
    s["issues"] = z.apply(lambda r: ", ".join(labels[m] for m in metrics if r[m] < -1), axis=1)
    s["needs_improvement"] = (s.ops_score < 45) | (s.issues.str.count(",") >= 1)  # low score or 2+ issues
    s = s.drop(columns=["revenue", "staff_hours", "size_sqft"]).round(2).sort_values("ops_score")
    s.reset_index().to_csv(REPORTS / "ops_scorecard.csv", index=False)

    fig, ax = plt.subplots(figsize=(8, 5))
    for fmt, c in [("Retail", BLUE), ("Restaurant", ORANGE)]:
        x = s[s.format == fmt]
        ax.scatter(x.wait_min, x.csat, s=40, color=c, label=fmt, alpha=0.8)
    for sid, r in s[s.needs_improvement].head(8).iterrows():
        ax.annotate(f"#{sid}", (r.wait_min, r.csat), fontsize=8, xytext=(4, 2), textcoords="offset points")
    ax.set(title="Customer satisfaction vs. wait time (2025)", xlabel="Avg wait (minutes)",
           ylabel="Avg satisfaction (1-5)")
    ax.legend(); fig.tight_layout(); fig.savefig(CHARTS / "ops_wait_vs_csat.png", dpi=120); plt.close(fig)
    return s


if __name__ == "__main__":
    daily, stores, products, psales = load()
    pnl = store_pnl(daily, stores)
    prods = product_analysis(products, psales)
    demand_patterns(daily, stores)
    ops = ops_scorecard(daily, stores, pnl)

    losing = pnl[pnl.net_profit < 0]
    print(f"{len(losing)} of {len(pnl)} stores lost money in {ANALYSIS_YEAR}:")
    print(losing[["store_name", "net_profit", "main_issue", "evidence"]].to_string(index=False))
    print("\nTop products:")
    print(prods.groupby("format").head(3)[["format", "product_name", "revenue", "yoy_growth_pct"]].to_string(index=False))
    print("\nStores needing operational improvement:")
    print(ops[ops.needs_improvement][["store_name", "ops_score", "issues"]].to_string())
