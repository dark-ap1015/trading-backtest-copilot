"""Gets CME 1-minute bars from Databento. Downloads cost money, so they are kept and never repeated.

Uses the volume-based continuous contract (for example ES.v.0), which follows whichever
contract trades the most. The real contract behind every bar is recorded.
"""

import json
import os
from pathlib import Path

import pandas as pd

from backend.engine.contracts import Contract
from backend.engine.sessions import session_schedule
from backend.market_data import DataError
from backend.settings import settings

DATASET = "GLBX.MDP3"
SCHEMA = "ohlcv-1m"


def _client():
    import databento

    key = os.environ.get("DATABENTO_API_KEY", "").strip()
    if not key:
        raise DataError("Add DATABENTO_API_KEY to your .env file first")
    return databento.Historical(key)


def _request(contract: Contract, start, end) -> dict:
    schedule = session_schedule(start, end)
    if schedule.empty:
        raise DataError("There are no trading days between those dates")
    if schedule["close"].iloc[-1] > pd.Timestamp.now("UTC"):
        raise DataError("The end date must be a trading day that has already finished")
    return {
        "dataset": DATASET,
        "schema": SCHEMA,
        "symbols": [f"{contract.symbol}.v.0"],
        "stype_in": "continuous",
        "start": schedule["open"].iloc[0].isoformat(),
        "end": schedule["close"].iloc[-1].isoformat(),
    }


def quote(contract: Contract, start, end, client=None) -> float:
    """The exact price in US dollars. Asking is free."""
    return float((client or _client()).metadata.get_cost(**_request(contract, start, end)))


def raw_path(contract: Contract, start, end) -> Path:
    first, last = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    return settings.data_path / "raw" / "databento" / f"{contract.symbol}_{first}_{last}.dbn.zst"


def _names_path(path: Path) -> Path:
    return path.with_name(path.name + ".contracts.json")


def download(contract: Contract, start, end, max_cost: float, client=None) -> tuple[Path, float]:
    """Buy the bars, but only if the price is still within max_cost."""
    path = raw_path(contract, start, end)
    if path.exists():
        raise DataError(f"Already downloaded: {path}. Import it instead of paying again.")
    client = client or _client()
    request = _request(contract, start, end)
    cost = float(client.metadata.get_cost(**request))
    if not cost <= max_cost:  # written this way so a nonsense limit also stops here
        raise DataError(f"This costs ${cost:.2f}, which is over your limit of ${max_cost:.2f}. Nothing was bought.")

    # Look up contract names before paying. This part is free.
    names = _contract_names(client, request)
    path.parent.mkdir(parents=True, exist_ok=True)
    _names_path(path).write_text(json.dumps(names, indent=2) + "\n")
    partial = path.with_name(path.name + ".part")
    partial.unlink(missing_ok=True)
    client.timeseries.get_range(**request, path=str(partial))
    partial.rename(path)
    return path, cost


def _contract_names(client, request: dict) -> list[dict]:
    """Which contract each instrument id meant, and when. Ids can be reused over time."""
    dates = {
        "start_date": request["start"][:10],
        "end_date": str((pd.Timestamp(request["end"]) + pd.Timedelta(days=1)).date()),
    }
    front = client.symbology.resolve(
        dataset=DATASET, symbols=request["symbols"], stype_in="continuous", stype_out="instrument_id", **dates
    )
    ids = sorted({entry["s"] for entries in front["result"].values() for entry in entries if entry["s"]})
    if not ids:
        raise DataError(f"Databento has no contracts for {request['symbols'][0]} on those dates. Nothing was bought.")
    named = client.symbology.resolve(
        dataset=DATASET, symbols=ids, stype_in="instrument_id", stype_out="raw_symbol", **dates
    )
    return [
        {"instrument_id": int(i), "from": entry["d0"], "to": entry["d1"], "contract": entry["s"]}
        for i, entries in named["result"].items()
        for entry in entries
    ]


def read_raw(path: Path) -> pd.DataFrame:
    """Read a downloaded file into the raw columns clean_bars expects. No network needed."""
    import databento

    if not path.exists() or not _names_path(path).exists():
        raise DataError(f"No complete download at {path}. Run the download command first.")
    frame = databento.DBNStore.from_file(path).to_df(map_symbols=False).reset_index()
    frame = frame.rename(columns={"ts_event": "ts"})
    frame["contract"] = None
    for name in json.loads(_names_path(path).read_text()):
        in_range = (frame["ts"] >= pd.Timestamp(name["from"], tz="UTC")) & (
            frame["ts"] < pd.Timestamp(name["to"], tz="UTC")
        )
        frame.loc[in_range & (frame["instrument_id"] == name["instrument_id"]), "contract"] = name["contract"]
    return frame
