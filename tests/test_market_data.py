import json

import databento_dbn as dbn
import numpy as np
import pandas as pd
import pytest
import requests

from backend.engine.bars import prior_day_levels, resample_bars, rth_only
from backend.engine.contracts import get_contract
from backend.engine.sessions import EASTERN
from backend.market_data import DataError, __main__, databento_source, store
from backend.market_data.synthetic import synthetic_bars
from backend.market_data.validate import clean_bars
from backend.settings import settings

ES = get_contract("ES")


@pytest.fixture(autouse=True)
def data_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    return tmp_path


def raw(start="2024-03-07", end="2024-03-12"):
    return synthetic_bars(ES, start, end)


def clean(frame, start="2024-03-07", end="2024-03-12"):
    return clean_bars(frame, ES, "synthetic", start, end)


def at(frame, eastern_time):
    """The row index of the bar at this Eastern time."""
    return frame.index[frame["ts"] == pd.Timestamp(eastern_time, tz=EASTERN)][0]


# Validation and coverage


def test_clean_data_is_complete_across_a_clock_change():
    bars, report = clean(raw())
    assert report.days["status"].tolist() == ["ok"] * 4
    assert report.days["bars"].tolist() == [23 * 60] * 4
    assert report.days["missing_bars"].sum() == 0
    assert report.left_out == report.outside_hours == {}
    assert bars["ts"].is_monotonic_increasing


@pytest.mark.parametrize(
    ("column", "value", "reason"),
    [
        ("close", 0.0, "zero"),
        ("open", np.nan, "missing"),
        ("low", 1.10, "valid tick"),
        ("high", 1.0, "does not contain"),
        ("volume", -1, "negative"),
        ("contract", None, "contract unknown"),
    ],
)
def test_bad_bars_are_left_out_and_counted(column, value, reason):
    frame = raw()
    row = at(frame, "2024-03-11 10:00")
    frame.loc[row, column] = value
    bars, report = clean(frame)
    assert list(report.left_out.values()) == [1]
    assert reason in next(iter(report.left_out))
    assert len(bars) == len(frame) - 1
    assert report.days.loc["2024-03-11", "missing_rth"] == 1


def test_duplicates():
    frame = raw()
    copy = frame.loc[[at(frame, "2024-03-11 10:00")]]
    conflict = frame.loc[[at(frame, "2024-03-11 11:00")]].assign(volume=7)
    bars, report = clean(pd.concat([frame, copy, conflict]))
    assert report.left_out == {"exact copy of another bar": 1, "two different bars for the same minute": 2}
    assert not bars["ts"].duplicated().any()


def test_gaps_are_reported_and_never_filled():
    frame = raw()
    eastern = frame["ts"].dt.tz_convert(EASTERN)
    monday_gap = (eastern >= "2024-03-11 10:00") & (eastern < "2024-03-11 10:30")
    tuesday = (eastern >= "2024-03-11 18:00") & (eastern < "2024-03-12 17:00")
    bars, report = clean(frame[~monday_gap & ~tuesday])
    monday = report.days.loc["2024-03-11"]
    assert (monday["status"], monday["missing_rth"], monday["longest_gap"]) == ("incomplete", 30, 30)
    assert report.days.loc["2024-03-12", "status"] == "missing"
    assert len(bars) == 3 * 23 * 60 - 30
    assert "2024-03-11 incomplete: 30 regular-hours minutes missing" in report.summary()


def test_a_file_full_of_bad_bars_is_refused():
    frame = raw()
    frame.loc[: len(frame) // 50, "close"] = 0
    with pytest.raises(DataError, match="Too many bad bars"):
        clean(frame)


def test_times_must_be_utc():
    frame = raw()
    frame["ts"] = frame["ts"].dt.tz_convert(EASTERN)
    with pytest.raises(DataError, match="UTC"):
        clean(frame)


def test_bars_after_an_early_close_are_reported():
    frame = synthetic_bars(ES, "2024-11-29", "2024-11-29")
    late = frame.tail(5).assign(ts=lambda f: f["ts"] + pd.Timedelta(minutes=5))
    bars, report = clean_bars(pd.concat([frame, late]), ES, "synthetic", "2024-11-29", "2024-11-29")
    assert report.outside_hours == {"2024-11-29": 5}
    assert len(bars) == 19 * 60 + 15
    assert "calendar may be wrong" in report.summary()


def test_the_old_afternoon_pause_is_not_a_gap():
    frame = synthetic_bars(ES, "2021-06-25", "2021-06-25")
    _, report = clean_bars(frame, ES, "synthetic", "2021-06-25", "2021-06-25")
    assert report.days["longest_gap"].tolist() == [0]
    assert report.days["missing_bars"].tolist() == [0]


def test_a_roll_day_keeps_one_contract():
    frame = raw()
    # The switch happens at midnight UTC: 20:00 ET, two hours into Tuesday's trading day.
    frame["contract"] = np.where(frame["ts"] < pd.Timestamp("2024-03-12", tz="UTC"), "ESH4", "ESM4")
    bars, report = clean(frame)
    assert report.left_out == {"old contract in the first hours of a roll day": 120}
    assert bars.groupby("trading_day")["contract"].nunique().max() == 1
    assert report.days["roll"].tolist() == [False, False, False, True]
    assert "2024-03-12 to ESM4" in report.summary()


# Longer bars and prior-day levels


def test_resampling_matches_the_minutes_inside_each_bar():
    bars, _ = clean(raw())
    five = resample_bars(bars, 5)
    first = bars.iloc[:5]
    row = five.iloc[0]
    assert (row["open"], row["close"]) == (first["open"].iloc[0], first["close"].iloc[-1])
    assert (row["high"], row["low"]) == (first["high"].max(), first["low"].min())
    assert five["volume"].sum() == bars["volume"].sum()
    assert row["end"] - row["ts"] == pd.Timedelta(minutes=5)


def test_long_bars_stop_at_the_session_close():
    bars, _ = clean(raw())
    four_hours = resample_bars(bars, 240)
    assert four_hours.groupby("trading_day").size().tolist() == [6] * 4
    last = four_hours[four_hours["trading_day"] == "2024-03-11"].iloc[-1]
    assert last["end"] == pd.Timestamp("2024-03-11 17:00", tz=EASTERN)


def test_regular_hours_bars_start_at_the_stock_open():
    bars, _ = clean(raw())
    hourly = resample_bars(bars, 60, rth=True)
    starts = hourly["ts"].dt.tz_convert(EASTERN).dt.strftime("%H:%M")
    assert starts.head(7).tolist() == ["09:30", "10:30", "11:30", "12:30", "13:30", "14:30", "15:30"]


def test_cutting_off_later_data_does_not_change_finished_bars():
    bars, _ = clean(raw())
    cut = pd.Timestamp("2024-03-11 11:02", tz=EASTERN)
    full = resample_bars(bars, 5)
    partial = resample_bars(bars[bars["ts"] < cut], 5)
    pd.testing.assert_frame_equal(
        full[full["end"] <= cut].reset_index(drop=True), partial[partial["end"] <= cut].reset_index(drop=True)
    )


def test_prior_day_levels_skip_the_weekend():
    bars, _ = clean(raw())
    levels = prior_day_levels(bars)
    friday = rth_only(bars[bars["trading_day"] == "2024-03-08"])
    assert levels.loc["2024-03-11"].tolist() == [friday["high"].max(), friday["low"].min(), friday["close"].iloc[-1]]
    assert levels.loc["2024-03-07"].isna().all()  # nothing before the first day


def test_prior_day_levels_are_empty_after_a_roll_or_a_missing_day():
    bars, _ = clean(raw())
    rolled = bars.assign(contract=np.where(bars["trading_day"] >= "2024-03-11", "ESM4", "ESH4"))
    levels = prior_day_levels(rolled)
    assert levels.loc["2024-03-11"].isna().all()
    assert levels.loc["2024-03-12"].notna().all()
    assert prior_day_levels(bars[bars["trading_day"] != "2024-03-08"]).loc["2024-03-11"].isna().all()


def test_prior_day_levels_ignore_a_stock_holiday():
    bars, _ = clean(synthetic_bars(ES, "2024-01-12", "2024-01-16"), "2024-01-12", "2024-01-16")
    friday = rth_only(bars[bars["trading_day"] == "2024-01-12"])
    levels = prior_day_levels(bars)
    assert levels.loc["2024-01-16", "prior_high"] == friday["high"].max()
    assert levels.loc["2024-01-15", "prior_high"] == friday["high"].max()


# Storage


def test_saving_and_loading_across_years():
    frame = synthetic_bars(ES, "2023-12-28", "2024-01-03")
    bars, report = clean(frame, "2023-12-28", "2024-01-03")
    store.save_bars("synthetic", "ES", bars, report.days)
    pd.testing.assert_frame_equal(store.load_bars("synthetic", "ES"), bars, check_dtype=False)
    one_day = store.load_bars("synthetic", "ES", "2024-01-02", "2024-01-02")
    assert one_day["trading_day"].nunique() == 1


def test_version_changes_only_when_bars_change():
    bars, report = clean(raw())
    first = store.save_bars("synthetic", "ES", bars, report.days)
    assert store.save_bars("synthetic", "ES", bars, report.days) == first
    changed = bars.copy()
    changed.loc[0, "volume"] += 1
    assert store.save_bars("synthetic", "ES", changed, report.days) != first


def test_saving_part_of_the_range_keeps_the_other_days():
    bars, report = clean(raw())
    version = store.save_bars("synthetic", "ES", bars, report.days)
    one, one_report = clean(raw(), "2024-03-08", "2024-03-08")
    assert store.save_bars("synthetic", "ES", one, one_report.days) == version
    assert len(store.load_coverage("synthetic", "ES")) == 4


def test_synthetic_data_is_never_returned_as_real():
    bars, report = clean(raw())
    store.save_bars("synthetic", "ES", bars, report.days)
    assert bars["contract"].str.startswith("SYNTHETIC").all()
    with pytest.raises(DataError, match="no databento data for ES"):
        store.load_bars("databento", "ES")


# Databento, using a fake client and a real DBN file built here


class FakeDatabento:
    def __init__(self, cost):
        self.cost = cost
        self.bought = 0
        self.metadata = self.symbology = self.timeseries = self

    def get_cost(self, **request):
        self.request = request
        return self.cost

    def resolve(self, symbols, stype_in, **_):
        if stype_in == "continuous":
            return {"result": {"ES.v.0": [{"d0": "2024-03-10", "d1": "2024-03-13", "s": "11"}]}}
        return {"result": {"11": [{"d0": "2024-03-10", "d1": "2024-03-13", "s": "ESM4"}]}}

    def get_range(self, path, **request):
        self.bought += 1
        start = pd.Timestamp(request["start"])
        meta = dbn.Metadata(
            dataset="GLBX.MDP3", start=start.value, stype_in=dbn.SType.CONTINUOUS,
            stype_out=dbn.SType.INSTRUMENT_ID, schema=dbn.Schema.OHLCV_1M, symbols=["ES.v.0"],
        )  # fmt: skip
        frame = synthetic_bars(ES, "2024-03-11", "2024-03-11")
        with open(path, "wb") as f:
            f.write(meta.encode())
            for bar in frame.itertuples():
                prices = [round(p * 1e9) for p in (bar.open, bar.high, bar.low, bar.close)]
                f.write(bytes(dbn.OHLCVMsg(dbn.RType.OHLCV_1M, 1, 11, bar.ts.value, *prices, bar.volume)))


DAY = ("2024-03-11", "2024-03-11")


def test_download_then_import():
    client = FakeDatabento(cost=1.25)
    path, cost = databento_source.download(ES, *DAY, max_cost=2, client=client)
    assert cost == 1.25
    assert client.request["start"] == "2024-03-10T22:00:00+00:00"  # Sunday 18:00 ET

    bars, report = clean_bars(databento_source.read_raw(path), ES, "databento", *DAY)
    assert report.days["status"].tolist() == ["ok"]
    assert bars["contract"].unique().tolist() == ["ESM4"]
    assert bars["close"].tolist() == synthetic_bars(ES, *DAY)["close"].tolist()

    with pytest.raises(DataError, match="Already downloaded"):
        databento_source.download(ES, *DAY, max_cost=2, client=client)
    assert client.bought == 1


def test_nothing_is_bought_over_the_limit():
    client = FakeDatabento(cost=5)
    with pytest.raises(DataError, match="Nothing was bought"):
        databento_source.download(ES, *DAY, max_cost=4.99, client=client)
    assert client.bought == 0


def test_unfinished_days_cannot_be_requested():
    tomorrow = str((pd.Timestamp.now() + pd.Timedelta(days=5)).date())
    with pytest.raises(DataError, match="already finished"):
        databento_source.quote(ES, "2024-03-11", tomorrow, client=FakeDatabento(1))


def test_a_blank_key_is_explained(monkeypatch):
    monkeypatch.setenv("DATABENTO_API_KEY", " ")
    with pytest.raises(DataError, match="Add DATABENTO_API_KEY"):
        databento_source.quote(ES, *DAY)


def test_no_connection_is_explained(monkeypatch, capsys):
    def offline(*args, **kwargs):
        raise requests.ConnectionError

    monkeypatch.setattr(databento_source, "quote", offline)
    monkeypatch.setattr("sys.argv", ["market_data", "quote", "ES", "--start", DAY[0], "--end", DAY[1]])
    assert __main__.main() == 1
    assert "couldn't reach Databento" in capsys.readouterr().err


def test_command_line_synthetic_and_report(monkeypatch, capsys, data_folder):
    def run(*args):
        monkeypatch.setattr("sys.argv", ["market_data", *args])
        return __main__.main()

    assert run("synthetic", "mes", "--start", "2024-03-07", "--end", "2024-03-12") == 0
    assert run("report", "MES", "--source", "synthetic") == 0
    output = capsys.readouterr().out
    assert "SYNTHETIC DATA" in output
    assert "Complete: 4" in output
    assert len(pd.read_csv(data_folder / "reports" / "MES_synthetic_coverage.csv")) == 4
    assert json.loads((data_folder / "bars/synthetic/MES/manifest.json").read_text())["source"] == "synthetic"

    assert run("report", "ES") == 1
    assert "Stopped: There is no databento data for ES" in capsys.readouterr().err
