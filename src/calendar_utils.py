"""Holiday / event calendar shared by the data generator and the forecast."""
import pandas as pd

EVENTS = ["New Year's Day", "Valentine's Day", "Mother's Day", "Independence Day",
          "Thanksgiving", "Black Friday", "Christmas Eve"]


def _nth_weekday(year, month, weekday, n):
    days = pd.date_range(f"{year}-{month:02d}-01", periods=31, freq="D")
    days = days[(days.month == month) & (days.dayofweek == weekday)]
    return days[n - 1]


def event_dates(year):
    tg = _nth_weekday(year, 11, 3, 4)  # 4th Thursday of November
    return {
        pd.Timestamp(f"{year}-01-01"): "New Year's Day",
        pd.Timestamp(f"{year}-02-14"): "Valentine's Day",
        _nth_weekday(year, 5, 6, 2): "Mother's Day",
        pd.Timestamp(f"{year}-07-04"): "Independence Day",
        tg: "Thanksgiving",
        tg + pd.Timedelta(days=1): "Black Friday",
        pd.Timestamp(f"{year}-12-24"): "Christmas Eve",
    }


def is_closed(dates):
    """All stores close on Christmas Day."""
    d = pd.DatetimeIndex(dates)
    return (d.month == 12) & (d.day == 25)


def calendar(start, end):
    """One row per open day with calendar features."""
    d = pd.date_range(start, end, freq="D")
    d = d[~is_closed(d)]
    events = {}
    for y in range(d.min().year, d.max().year + 1):
        events.update(event_dates(y))
    cal = pd.DataFrame({"date": d})
    cal["event"] = cal["date"].map(events).fillna("None")
    cal["dow"] = cal["date"].dt.dayofweek
    cal["month"] = cal["date"].dt.month
    cal["doy"] = cal["date"].dt.dayofyear
    # days in the Christmas shopping run-up
    cal["holiday_season"] = ((cal["month"] == 12) & (cal["date"].dt.day < 25)).astype(int)
    return cal
