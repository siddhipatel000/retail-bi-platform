"""Generate a realistic synthetic dataset for a 50-location retail & restaurant chain.

Outputs (data/raw/):
  stores.csv               one row per location (format, size, rent, region...)
  products.csv             20 products (10 retail, 10 restaurant) with price & cost
  daily_store_sales.csv    2 years of daily traffic, revenue, costs, staffing, ops KPIs
  monthly_product_sales.csv  units & revenue by store, product and month

A handful of stores are given hidden problems (high rent, falling traffic,
high food waste, chronic overstaffing) so the analysis has something real to find.
"""
import numpy as np
import pandas as pd

from calendar_utils import calendar
from config import RAW, HISTORY_START, HISTORY_END, LABOR_STANDARDS

rng = np.random.default_rng(2025)
N_STORES, N_RETAIL = 50, 30

CITIES = [("Seattle", "West"), ("Portland", "West"), ("San Diego", "West"), ("Denver", "West"),
          ("Phoenix", "West"), ("Sacramento", "West"), ("Dallas", "South"), ("Austin", "South"),
          ("Houston", "South"), ("Atlanta", "South"), ("Miami", "South"), ("Nashville", "South"),
          ("Charlotte", "South"), ("Chicago", "Midwest"), ("Minneapolis", "Midwest"),
          ("Columbus", "Midwest"), ("Detroit", "Midwest"), ("Kansas City", "Midwest"),
          ("Boston", "Northeast"), ("New York", "Northeast"), ("Philadelphia", "Northeast"),
          ("Pittsburgh", "Northeast"), ("Baltimore", "Northeast")]
REGION = {  # rent $/sqft/yr, hourly wage
    "West": (38, 21.0), "South": (24, 16.5), "Midwest": (22, 17.0), "Northeast": (42, 22.0)}

DOW = {"Retail":     [0.85, 0.80, 0.85, 0.95, 1.10, 1.45, 1.20],
       "Restaurant": [0.75, 0.80, 0.90, 1.00, 1.35, 1.50, 1.10]}
MONTH = {"Retail":     [0.85, 0.85, 0.95, 0.95, 1.00, 1.00, 1.00, 1.05, 0.95, 0.95, 1.10, 1.40],
         "Restaurant": [0.85, 0.90, 0.95, 1.00, 1.05, 1.12, 1.15, 1.10, 1.00, 0.95, 0.95, 1.05]}
EVENT = {"Retail": {"New Year's Day": 0.6, "Valentine's Day": 1.1, "Mother's Day": 1.2,
                    "Independence Day": 0.8, "Thanksgiving": 0.45, "Black Friday": 2.3,
                    "Christmas Eve": 1.3},
         "Restaurant": {"New Year's Day": 1.2, "Valentine's Day": 1.6, "Mother's Day": 1.7,
                        "Independence Day": 1.3, "Thanksgiving": 0.5, "Black Friday": 1.2,
                        "Christmas Eve": 0.8}}

PRODUCTS = [  # name, category, format, price, cost share, popularity, peak months
    ("Wireless Earbuds", "Electronics", "Retail", 49.0, 0.55, 1.0, {11: 1.6, 12: 2.0}),
    ("Phone Charger", "Electronics", "Retail", 19.0, 0.35, 1.3, {}),
    ("Bluetooth Speaker", "Electronics", "Retail", 79.0, 0.60, 0.6, {6: 1.3, 7: 1.3, 12: 1.8}),
    ("Running Shoes", "Apparel", "Retail", 89.0, 0.50, 0.7, {1: 1.5, 3: 1.2}),
    ("Cotton T-Shirt", "Apparel", "Retail", 18.0, 0.40, 1.2, {5: 1.2, 6: 1.3, 7: 1.3}),
    ("Water Bottle", "Home", "Retail", 22.0, 0.40, 1.0, {6: 1.4, 7: 1.5, 8: 1.3}),
    ("Scented Candle", "Home", "Retail", 16.0, 0.30, 0.8, {10: 1.3, 11: 1.5, 12: 1.8}),
    ("Holiday Gift Set", "Seasonal", "Retail", 35.0, 0.45, 0.3, {11: 3.0, 12: 6.0}),
    ("Snack Box", "Grocery", "Retail", 9.0, 0.55, 1.4, {}),
    ("Sunscreen", "Health", "Retail", 12.0, 0.40, 0.6, {5: 1.8, 6: 2.5, 7: 2.5, 8: 1.8}),
    ("Classic Burger", "Mains", "Restaurant", 13.0, 0.34, 1.5, {}),
    ("Chicken Sandwich", "Mains", "Restaurant", 12.0, 0.32, 1.3, {}),
    ("Caesar Salad", "Mains", "Restaurant", 11.0, 0.28, 0.7, {5: 1.3, 6: 1.4, 7: 1.4}),
    ("Margherita Pizza", "Mains", "Restaurant", 15.0, 0.25, 1.0, {}),
    ("Fries", "Sides", "Restaurant", 5.0, 0.18, 1.6, {}),
    ("Iced Coffee", "Drinks", "Restaurant", 5.0, 0.20, 0.9, {5: 1.4, 6: 1.8, 7: 2.0, 8: 1.8}),
    ("Hot Coffee", "Drinks", "Restaurant", 3.5, 0.15, 1.1, {1: 1.5, 2: 1.4, 11: 1.3, 12: 1.5}),
    ("Milkshake", "Desserts", "Restaurant", 6.5, 0.30, 0.6, {6: 1.5, 7: 1.6}),
    ("Kids Meal", "Mains", "Restaurant", 8.0, 0.35, 0.7, {}),
    ("Chocolate Brownie", "Desserts", "Restaurant", 4.5, 0.22, 0.8, {2: 1.6, 12: 1.3}),
]

# Hidden problems planted in specific stores: the analysis should rediscover these.
PROBLEMS = {3: "high_rent", 17: "high_rent", 8: "declining", 22: "declining",
            33: "high_waste", 41: "high_waste", 12: "overstaffed", 45: "overstaffed"}


def make_stores():
    rows = []
    for i in range(N_STORES):
        sid = i + 1
        fmt = "Retail" if i < N_RETAIL else "Restaurant"
        city, region = CITIES[rng.integers(len(CITIES))]
        rent_psf, wage = REGION[region]
        size = int(rng.uniform(8000, 18000) if fmt == "Retail" else rng.uniform(2500, 5000))
        problem = PROBLEMS.get(sid, "none")
        rows.append(dict(
            store_id=sid,
            store_name=f"{city} {'Shop' if fmt == 'Retail' else 'Kitchen'} #{sid:02d}",
            city=city, region=region, format=fmt, size_sqft=size,
            open_date=str(pd.Timestamp("2015-01-01") + pd.Timedelta(days=int(rng.integers(0, 3000))))[:10],
            monthly_rent=round(size * rent_psf * rng.uniform(0.85, 1.15)
                               * (2.8 if problem == "high_rent" else 1) / 12, 0),
            monthly_utilities=round(size * (0.25 if fmt == "Retail" else 0.9) * rng.uniform(0.9, 1.1), 0),
            # marketing, insurance, card fees, repairs, admin: fixed, sized when the store was planned
            monthly_other_opex=0.0,
            hourly_wage=round(wage * rng.uniform(0.95, 1.05), 2),
            # hidden drivers (not written to CSV)
            h_problem=problem,
            h_base_tx=(rng.uniform(250, 600) if fmt == "Retail" else rng.uniform(260, 600)),
            h_ticket=(rng.uniform(30, 45) if fmt == "Retail" else rng.uniform(22, 34)),
            h_growth=(rng.uniform(-0.30, -0.25) if problem == "declining" else rng.normal(0.05, 0.05)),
            h_ops=rng.normal(-1.5 if problem in ("high_waste",) else 0, 0.7),
            h_sched=(1.6 if problem == "overstaffed" else rng.normal(1.0, 0.08)),
        ))
    df = pd.DataFrame(rows)
    planned_rev = df.h_base_tx * df.h_ticket * 365 * df.format.map(
        {f: np.mean(DOW[f]) * np.mean(MONTH[f]) for f in DOW})
    df["monthly_other_opex"] = (planned_rev * df.format.map({"Retail": 0.20, "Restaurant": 0.35})
                                * rng.uniform(0.95, 1.05, len(df)) / 12).round(0)
    return df


def make_daily(stores):
    cal = calendar(HISTORY_START, HISTORY_END)
    t = (cal["date"] - pd.Timestamp(HISTORY_START)).dt.days.to_numpy() / 365.0
    frames = []
    for s in stores.itertuples():
        fmt, std = s.format, LABOR_STANDARDS[s.format]
        dow = np.array(DOW[fmt])[cal["dow"]]
        mon = np.array(MONTH[fmt])[cal["month"] - 1]
        evt = cal["event"].map(EVENT[fmt]).fillna(1.0).to_numpy()
        expected = s.h_base_tx * dow * mon * (1 + s.h_growth) ** t
        tx = rng.poisson(expected * evt * rng.lognormal(0, 0.07, len(cal)))

        ticket = s.h_ticket * (1.03 ** t) * rng.normal(1, 0.04, len(cal))
        ticket *= np.where(cal["event"].eq("Black Friday") & (fmt == "Retail"), 1.15, 1.0)
        revenue = tx * ticket

        waste_base = 1.5 if fmt == "Retail" else 4.0       # shrink % (retail) / food waste % (restaurant)
        waste = np.clip(waste_base - 0.6 * s.h_ops + (5.5 if s.h_problem == "high_waste" else 0)
                        + rng.normal(0, 0.4, len(cal)), 0.3, None)
        cogs_rate = (0.57 if fmt == "Retail" else 0.30) + 1.5 * (waste - waste_base) / 100
        cogs = revenue * (cogs_rate + rng.normal(0, 0.008, len(cal)))

        floor_hours = std["min_staff"] * std["open_hours"]
        needed = np.maximum(tx / std["tx_per_labor_hour"], floor_hours)
        # managers schedule from typical weekday/month patterns; they miss event spikes
        planned = np.maximum(expected / std["tx_per_labor_hour"], floor_hours)
        staff_hours = np.round(planned * s.h_sched * rng.normal(1, 0.06, len(cal)) * 2) / 2
        staff_hours = np.maximum(staff_hours, floor_hours)
        coverage = staff_hours / needed

        base_wait = 3.0 if fmt == "Retail" else 11.0
        wait = base_wait * np.exp(1.3 * np.clip(1 - coverage, -0.4, 1)) * np.exp(-0.15 * s.h_ops) \
            * rng.lognormal(0, 0.10, len(cal))
        csat = np.clip(4.35 + 0.18 * s.h_ops - 0.35 * (wait / base_wait - 1)
                       + rng.normal(0, 0.12, len(cal)), 1, 5)

        frames.append(pd.DataFrame({
            "date": cal["date"].dt.date, "store_id": s.store_id, "transactions": tx,
            "revenue": revenue.round(2), "cogs": cogs.round(2), "staff_hours": staff_hours,
            "labor_cost": (staff_hours * s.hourly_wage).round(2),
            "avg_wait_minutes": wait.round(1), "customer_satisfaction": csat.round(2),
            "waste_pct": waste.round(2)}))
    return pd.concat(frames, ignore_index=True)


def make_products():
    return pd.DataFrame([dict(product_id=i + 1, product_name=n, category=c, format=f,
                              unit_price=p, unit_cost=round(p * cs, 2))
                         for i, (n, c, f, p, cs, *_rest) in enumerate(PRODUCTS)])


def make_product_sales(stores, daily, products):
    daily = daily.assign(month=pd.to_datetime(daily["date"]).dt.to_period("M").astype(str))
    monthly = daily.groupby(["store_id", "month"], as_index=False)["revenue"].sum()
    rows = []
    for s in stores.itertuples():
        prods = [(pid, p) for pid, p in enumerate(PRODUCTS, start=1) if p[2] == s.format]
        pop = np.array([p[5] for _, p in prods])
        store_mix = rng.dirichlet(pop * 25)                      # each store has its own taste
        for m in monthly[monthly.store_id == s.store_id].itertuples():
            mon = int(m.month[-2:])
            year_bump = np.array([1.25 if (p[0] == "Iced Coffee" and m.month >= "2025") else
                                  0.85 if (p[0] == "Phone Charger" and m.month >= "2025") else 1.0
                                  for _, p in prods])
            w = store_mix * np.array([p[6].get(mon, 1.0) for _, p in prods]) * year_bump
            w = w / w.sum() * rng.normal(1, 0.04, len(w))
            for (pid, p), share in zip(prods, w):
                units = int(round(m.revenue * share / p[3]))
                rows.append(dict(month=m.month, store_id=s.store_id, product_id=pid,
                                 units=units, revenue=round(units * p[3], 2)))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    stores = make_stores()
    daily = make_daily(stores)
    products = make_products()
    psales = make_product_sales(stores, daily, products)

    stores.loc[:, ~stores.columns.str.startswith("h_")].to_csv(RAW / "stores.csv", index=False)
    products.to_csv(RAW / "products.csv", index=False)
    daily.to_csv(RAW / "daily_store_sales.csv", index=False)
    psales.to_csv(RAW / "monthly_product_sales.csv", index=False)
    print(f"stores={len(stores)} daily_rows={len(daily):,} product_rows={len(psales):,}")
