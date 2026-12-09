"""Daily demand (transactions) forecast for every store.

Three models are compared on a hold-out quarter (Q4 2025):
  1. Seasonal naive   - same weekday 52 weeks earlier (the baseline to beat)
  2. Regression       - per-store log-linear model: trend + weekday + month + holiday effects
  3. Gradient boosting - one global model across all stores (scikit-learn HistGradientBoosting)
The best model by WAPE is refit on all history and used to forecast Q1 2026.
"""
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

from calendar_utils import EVENTS, calendar
from config import (BACKTEST_CUTOFF, CHARTS, DB_PATH, FORECAST_END, FORECAST_START,
                    HISTORY_START, REPORTS)

plt.style.use("seaborn-v0_8-whitegrid")


def load():
    con = sqlite3.connect(DB_PATH)
    df = pd.read_sql("SELECT d.date, d.store_id, d.transactions, d.revenue, s.format "
                     "FROM daily_store_sales d JOIN stores s USING (store_id)", con,
                     parse_dates=["date"])
    cal = calendar(df.date.min(), df.date.max())
    return df.merge(cal, on="date")


def design(frame):
    """One-hot calendar features + time trend (years since start)."""
    X = pd.DataFrame(index=frame.index)
    X["t"] = (frame.date - pd.Timestamp(HISTORY_START)).dt.days / 365
    for d in range(1, 7):
        X[f"dow_{d}"] = (frame.dow == d).astype(float)
    for m in range(2, 13):
        X[f"month_{m}"] = (frame.month == m).astype(float)
    for e in EVENTS:
        X[f"evt_{e}"] = (frame.event == e).astype(float)
    X["holiday_season"] = frame.holiday_season
    return X


# ---------------------------------------------------------------- models
def seasonal_naive(train, test):
    lag = train[["date", "store_id", "transactions"]].copy()
    lag["date"] = lag.date + pd.Timedelta(days=364)
    out = test[["date", "store_id"]].merge(lag, on=["date", "store_id"], how="left")
    # fallback where last year was a closed day: store's weekday average
    fallback = test.merge(train.groupby(["store_id", "dow"]).transactions.mean().rename("fb"),
                          on=["store_id", "dow"]).fb
    return out.transactions.fillna(fallback).to_numpy()


def regression(train, test):
    pred = pd.Series(index=test.index, dtype=float)
    for sid, tr in train.groupby("store_id"):
        te = test[test.store_id == sid]
        model = Ridge(alpha=0.5).fit(design(tr), np.log1p(tr.transactions))
        pred.loc[te.index] = np.expm1(model.predict(design(te)))
    return pred.to_numpy()


def gradient_boosting(train, test):
    """Global model on each store's demand relative to its own recent level."""
    recent = train[train.date > train.date.max() - pd.Timedelta(days=182)]
    level = np.log1p(recent.groupby("store_id").transactions.mean())

    def feats(f):
        X = f[["dow", "month", "doy", "holiday_season"]].copy()
        X["event"] = f.event.map({e: i for i, e in enumerate(["None"] + EVENTS)})
        X["restaurant"] = (f.format == "Restaurant").astype(int)
        return X

    y = np.log1p(train.transactions) - train.store_id.map(level)
    model = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.05,
                                          categorical_features=[4, 5], random_state=0)
    model.fit(feats(train), y)
    return np.expm1(model.predict(feats(test)) + test.store_id.map(level).to_numpy())


MODELS = {"Seasonal naive": seasonal_naive, "Regression (trend + seasonality)": regression,
          "Gradient boosting": gradient_boosting}


def metrics(actual, pred):
    err = pred - actual
    return {"WAPE %": 100 * np.abs(err).sum() / actual.sum(),
            "MAPE %": 100 * np.mean(np.abs(err) / np.maximum(actual, 1)),
            "Bias %": 100 * err.sum() / actual.sum()}


def backtest(df):
    train = df[df.date <= BACKTEST_CUTOFF]
    test = df[df.date > BACKTEST_CUTOFF].reset_index(drop=True)
    rows, preds = [], {}
    for name, fn in MODELS.items():
        preds[name] = fn(train, test)
        rows.append({"model": name, **metrics(test.transactions.to_numpy(), preds[name])})
    res = pd.DataFrame(rows).round(2).sort_values("WAPE %")
    res.to_csv(REPORTS / "forecast_backtest.csv", index=False)

    best = res.iloc[0].model
    total = test.assign(pred=preds[best], naive=preds["Seasonal naive"]).groupby("date")[
        ["transactions", "pred", "naive"]].sum()
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(total.index, total.transactions, color="black", lw=1.2, label="Actual")
    ax.plot(total.index, total.pred, color="#2563eb", lw=1.2, label=best)
    ax.plot(total.index, total.naive, color="#9ca3af", lw=1, ls="--", label="Seasonal naive")
    ax.set(title="Back-test: Q4 2025 chain-wide daily transactions", ylabel="Transactions")
    ax.legend(); fig.tight_layout(); fig.savefig(CHARTS / "forecast_backtest.png", dpi=120); plt.close(fig)
    return res, best


def forecast_future(df, best):
    future = calendar(FORECAST_START, FORECAST_END)
    stores = df[["store_id", "format"]].drop_duplicates()
    future = future.merge(stores, how="cross").reset_index(drop=True)
    future["forecast_transactions"] = np.round(MODELS[best](df, future), 0)

    # revenue = forecast traffic x each store's average ticket over the last 90 days
    recent = df[df.date > df.date.max() - pd.Timedelta(days=90)].groupby("store_id")
    ticket = recent.revenue.sum() / recent.transactions.sum()
    future["forecast_revenue"] = (future.forecast_transactions * future.store_id.map(ticket)).round(0)
    out = future[["date", "store_id", "format", "event", "forecast_transactions", "forecast_revenue"]]
    out.to_csv(REPORTS / "demand_forecast_daily_q1_2026.csv", index=False)

    # outlook vs the same quarter last year
    last = df[(df.date >= "2025-01-01") & (df.date <= "2025-03-31")].groupby("store_id").transactions.sum()
    outlook = out.groupby("store_id").agg(forecast_q1_2026=("forecast_transactions", "sum"))
    outlook["actual_q1_2025"] = last
    outlook["growth_pct"] = (100 * (outlook.forecast_q1_2026 / outlook.actual_q1_2025 - 1)).round(1)
    weekly = out.assign(week=out.date.dt.to_period("W-SUN").dt.start_time).groupby(
        ["store_id", "week"]).forecast_transactions.sum()
    outlook["peak_week"] = weekly.groupby("store_id").idxmax().map(lambda x: x[1].date())
    outlook.reset_index().to_csv(REPORTS / "demand_outlook_by_store.csv", index=False)

    hist = df[df.date >= "2025-07-01"].groupby(["date", "format"]).transactions.sum().unstack()
    fut = out.groupby(["date", "format"]).forecast_transactions.sum().unstack()
    fig, ax = plt.subplots(figsize=(11, 4))
    for fmt, c in [("Retail", "#2563eb"), ("Restaurant", "#f59e0b")]:
        ax.plot(hist.index, hist[fmt], color=c, lw=1, label=f"{fmt} actual")
        ax.plot(fut.index, fut[fmt], color=c, lw=1.2, ls="--", label=f"{fmt} forecast")
    ax.axvline(pd.Timestamp(FORECAST_START), color="black", lw=0.8)
    ax.set(title="Chain-wide daily transactions: history and Q1 2026 forecast", ylabel="Transactions")
    ax.legend(ncol=2); fig.tight_layout(); fig.savefig(CHARTS / "demand_forecast.png", dpi=120); plt.close(fig)
    return out, outlook


if __name__ == "__main__":
    data = load()
    res, best = backtest(data)
    print("Back-test on Q4 2025 (lower is better):")
    print(res.to_string(index=False))
    print(f"\nBest model: {best}")
    fc, outlook = forecast_future(data, best)
    print(f"Forecast rows: {len(fc):,}; chain Q1 2026 transactions vs Q1 2025: "
          f"{100 * (outlook.forecast_q1_2026.sum() / outlook.actual_q1_2025.sum() - 1):+.1f}%")
