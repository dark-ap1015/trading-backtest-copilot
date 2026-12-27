"""Bars on disk: data/bars/<source>/<symbol>/<year>.parquet, plus a manifest.

Real and synthetic bars live in different folders, and every load names its source, so
made-up prices can't be mistaken for real ones.
"""

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import pandas as pd

from backend.market_data import DataError
from backend.settings import settings

Source = Literal["databento", "synthetic"]


def _folder(source: Source, symbol: str) -> Path:
    return settings.data_path / "bars" / source / symbol


def _year_files(folder: Path) -> list[Path]:
    return sorted(folder.glob("[0-9][0-9][0-9][0-9].parquet"))


def _write(frame: pd.DataFrame, path: Path) -> None:
    """Write beside the target, then swap, so a crash can't leave half a file."""
    temporary = path.with_suffix(".tmp")
    frame.to_parquet(temporary, index=False)
    os.replace(temporary, path)


def save_bars(source: Source, symbol: str, bars: pd.DataFrame, days: pd.DataFrame) -> str:
    """Save cleaned bars and coverage. Replaces any stored days in the same date range.

    Returns the data version, which changes whenever any stored bar changes.
    """
    folder = _folder(source, symbol)
    folder.mkdir(parents=True, exist_ok=True)
    first, last = days.index[0], days.index[-1]

    for year in range(first.year, last.year + 1):
        path = folder / f"{year}.parquet"
        parts = [bars[bars["trading_day"].dt.year == year]]
        if path.exists():
            stored = pd.read_parquet(path)
            parts.append(stored[(stored["trading_day"] < first) | (stored["trading_day"] > last)])
        merged = pd.concat([p for p in parts if len(p)] or parts[:1]).sort_values("ts")
        if len(merged):
            _write(merged, path)
        else:
            path.unlink(missing_ok=True)

    coverage_path = folder / "coverage.parquet"
    coverage = days.reset_index()
    if coverage_path.exists():
        stored = pd.read_parquet(coverage_path)
        stored = stored[(stored["trading_day"] < first) | (stored["trading_day"] > last)]
        coverage = pd.concat([p for p in (stored, coverage) if len(p)]).sort_values("trading_day")
    _write(coverage, coverage_path)

    digest = hashlib.sha256()
    for path in _year_files(folder):
        digest.update(pd.util.hash_pandas_object(pd.read_parquet(path), index=False).to_numpy().tobytes())
    version = digest.hexdigest()[:16]
    manifest = {
        "source": source,
        "symbol": symbol,
        "data_version": version,
        "first_day": str(coverage["trading_day"].min().date()),
        "last_day": str(coverage["trading_day"].max().date()),
        "saved_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return version


def read_manifest(source: Source, symbol: str) -> dict:
    path = _folder(source, symbol) / "manifest.json"
    if not path.exists():
        raise DataError(f"There is no {source} data for {symbol} yet. See 'Futures data' in the README.")
    return json.loads(path.read_text())


def load_coverage(source: Source, symbol: str) -> pd.DataFrame:
    read_manifest(source, symbol)
    return pd.read_parquet(_folder(source, symbol) / "coverage.parquet").set_index("trading_day")


def load_bars(source: Source, symbol: str, start=None, end=None) -> pd.DataFrame:
    """1-minute bars for the trading days start to end, both included."""
    manifest = read_manifest(source, symbol)
    first = pd.Timestamp(start or manifest["first_day"])
    last = pd.Timestamp(end or manifest["last_day"])
    files = [f for f in _year_files(_folder(source, symbol)) if first.year <= int(f.stem) <= last.year]
    frames = [pd.read_parquet(f) for f in files]
    bars = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if len(bars):
        bars = bars[bars["trading_day"].between(first, last)].reset_index(drop=True)
    if bars.empty:
        raise DataError(f"There are no {source} bars for {symbol} from {first.date()} to {last.date()}")
    return bars
