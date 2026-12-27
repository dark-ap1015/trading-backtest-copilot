"""Command line tools for futures data. Run: python -m backend.market_data --help"""

import argparse
import sys

import requests

from backend.engine.contracts import CONTRACTS, get_contract
from backend.market_data import DataError, databento_source, store
from backend.market_data.synthetic import synthetic_bars
from backend.market_data.validate import CoverageReport, clean_bars
from backend.settings import settings


def _save(source: store.Source, symbol: str, raw, args) -> None:
    bars, report = clean_bars(raw, get_contract(symbol), source, args.start, args.end)
    version = store.save_bars(source, symbol, bars, report.days)
    _show(report)
    print(f"  Data version: {version}\n")


def _show(report: CoverageReport) -> None:
    folder = settings.data_path / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{report.symbol}_{report.source}_coverage.csv"
    report.days.to_csv(path)
    print(report.summary())
    print(f"  Every day: {path}")


def _synthetic(args) -> None:
    print("SYNTHETIC DATA: random prices for development only.\n")
    for symbol in args.symbols:
        _save("synthetic", symbol, synthetic_bars(get_contract(symbol), args.start, args.end), args)


def _quote(args) -> None:
    total = 0.0
    for symbol in args.symbols:
        cost = databento_source.quote(get_contract(symbol), args.start, args.end)
        total += cost
        print(f"{symbol:4} ${cost:.2f}")
    print(f"Total ${total:.2f}. Nothing was bought.")


def _download(args) -> None:
    remaining = args.max_cost
    for symbol in args.symbols:
        path, cost = databento_source.download(get_contract(symbol), args.start, args.end, remaining)
        remaining -= cost
        print(f"{symbol}: bought for ${cost:.2f}, saved to {path}")


def _import(args) -> None:
    for symbol in args.symbols:
        path = databento_source.raw_path(get_contract(symbol), args.start, args.end)
        _save("databento", symbol, databento_source.read_raw(path), args)


def _report(args) -> None:
    for symbol in args.symbols:
        _show(CoverageReport(symbol, args.source, store.load_coverage(args.source, symbol)))


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.market_data", description="Futures data tools")
    commands = parser.add_subparsers(required=True)

    def add(name: str, run, help: str, dates: bool = True) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help)
        command.set_defaults(run=run)
        command.add_argument("symbols", nargs="+", type=str.upper, choices=list(CONTRACTS))
        if dates:
            command.add_argument("--start", required=True, help="first trading day, YYYY-MM-DD")
            command.add_argument("--end", required=True, help="last trading day, YYYY-MM-DD")
        return command

    add("synthetic", _synthetic, "make random bars for development")
    add("quote", _quote, "ask Databento for the exact price (free)")
    add("download", _download, "buy bars from Databento (costs money)").add_argument(
        "--max-cost", required=True, type=float, help="most you will pay in total, in US dollars"
    )
    add("import", _import, "check and store bars you downloaded")
    add("report", _report, "show the coverage of stored bars", dates=False).add_argument(
        "--source", choices=["databento", "synthetic"], default="databento"
    )

    args = parser.parse_args()
    try:
        args.run(args)
    except requests.RequestException:
        print("Stopped: couldn't reach Databento. Check your connection and try again.", file=sys.stderr)
        return 1
    except (DataError, ValueError) as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        # Databento's own errors, such as a rejected key or a date it has no data for.
        if type(e).__module__.startswith("databento"):
            print(f"Databento refused the request: {e}", file=sys.stderr)
            return 1
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
