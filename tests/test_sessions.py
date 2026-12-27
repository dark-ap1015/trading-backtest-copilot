import pandas as pd
import pytest

from backend.engine.sessions import EASTERN, assign_trading_days, session_schedule


def day(date):
    return session_schedule(date, date).iloc[0]


def utc(text):
    return pd.Timestamp(text, tz="UTC")


def trading_day_of(eastern_time, start="2024-01-02", end="2024-12-31"):
    ts = pd.Series([pd.Timestamp(eastern_time, tz=EASTERN).tz_convert("UTC")])
    result = assign_trading_days(ts, session_schedule(start, end)).iloc[0]
    return None if pd.isna(result) else str(result.date())


@pytest.mark.parametrize(
    ("date", "opens", "rth_opens", "closes"),
    [
        # Clocks went forward on Sunday 10 March 2024.
        ("2024-03-08", "2024-03-07 23:00", "2024-03-08 14:30", "2024-03-08 22:00"),
        ("2024-03-11", "2024-03-10 22:00", "2024-03-11 13:30", "2024-03-11 21:00"),
        # Clocks went back on Sunday 3 November 2024.
        ("2024-11-01", "2024-10-31 22:00", "2024-11-01 13:30", "2024-11-01 21:00"),
        ("2024-11-04", "2024-11-03 23:00", "2024-11-04 14:30", "2024-11-04 22:00"),
    ],
)
def test_daylight_saving_moves_utc_times_not_eastern_times(date, opens, rth_opens, closes):
    session = day(date)
    assert (session["open"], session["rth_open"], session["close"]) == (utc(opens), utc(rth_opens), utc(closes))


@pytest.mark.parametrize(
    ("eastern_time", "expected"),
    [
        ("2024-03-10 18:00", "2024-03-11"),  # Sunday open belongs to Monday
        ("2024-03-10 17:59", None),  # before the Sunday open
        ("2024-03-11 16:59", "2024-03-11"),
        ("2024-03-11 17:00", None),  # the daily break
        ("2024-03-11 17:59", None),
        ("2024-03-11 18:00", "2024-03-12"),
        ("2024-03-08 17:00", None),  # Friday close
        ("2024-03-09 12:00", None),  # Saturday
    ],
)
def test_which_trading_day_a_time_belongs_to(eastern_time, expected):
    assert trading_day_of(eastern_time) == expected


def test_early_close_after_thanksgiving():
    session = day("2024-11-29")
    assert session["early_close"]
    assert session["stocks_open"]
    assert session["rth_close"] == session["close"] == utc("2024-11-29 18:15")
    assert not day("2024-12-02")["early_close"]


def test_holidays():
    days = session_schedule("2024-12-23", "2024-12-27").index.strftime("%m-%d").tolist()
    assert days == ["12-23", "12-24", "12-26", "12-27"]
    assert not day("2024-01-15")["stocks_open"]  # Martin Luther King Jr. Day: futures only


def test_a_day_that_shuts_before_the_stock_open_has_no_regular_hours():
    good_friday = day("2023-04-07")
    assert pd.isna(good_friday["rth_open"])
    assert good_friday["early_close"]


def test_national_day_of_mourning_2025_was_a_short_session():
    mourning = day("2025-01-09")
    assert (mourning["open"], mourning["close"]) == (utc("2025-01-08 23:00"), utc("2025-01-09 14:30"))
    assert mourning["early_close"]
    assert not mourning["stocks_open"]
    assert pd.isna(mourning["rth_open"])
    assert trading_day_of("2025-01-09 09:29", "2025-01-08", "2025-01-10") == "2025-01-09"
    assert trading_day_of("2025-01-09 09:30", "2025-01-08", "2025-01-10") is None
    assert trading_day_of("2025-01-09 18:00", "2025-01-08", "2025-01-10") == "2025-01-10"


def test_the_old_afternoon_pause():
    assert trading_day_of("2021-06-25 16:20", "2021-06-24", "2021-06-28") is None
    assert trading_day_of("2021-06-25 16:30", "2021-06-24", "2021-06-28") == "2021-06-25"
    assert trading_day_of("2021-06-28 16:20", "2021-06-24", "2021-06-28") == "2021-06-28"


def test_reversed_dates_are_rejected():
    with pytest.raises(ValueError, match="after the end"):
        session_schedule("2024-02-01", "2024-01-01")
