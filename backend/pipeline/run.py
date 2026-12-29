"""Runs every step for one confirmed strategy. No database here, so it can also run from the command line."""

from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd

from backend.engine.evaluation import ENGINE_VERSION, run_backtest
from backend.engine.profiles import PropProfile
from backend.engine.trades import Costs
from backend.market_data import DataError
from backend.market_data.store import Source, load_bars, read_manifest
from backend.pipeline import PipelineError
from backend.pipeline.llm import Usage
from backend.pipeline.results import build_result, verdict
from backend.pipeline.review import write_review
from backend.pipeline.sandbox import E2BBox
from backend.pipeline.signals import BoxFactory, make_signals, strategy_bars
from backend.pipeline.spec import StrategySpec

UNSEEN_SHARE = 0.2  # the most recent days, kept back for one final check
MIN_DAYS = 50


@dataclass
class Job:
    spec: StrategySpec
    profile: PropProfile
    costs: Costs
    source: Source
    start: str | None = None
    end: str | None = None
    # A final check reruns accepted code on the days that were kept back.
    unseen_from: str | None = None
    code: str | None = None


@dataclass
class Outcome:
    code: str
    result: dict
    review: dict | None
    period: dict
    data_version: str
    engine_version: str = ENGINE_VERSION


@dataclass
class Progress:
    on_stage: Callable[[str], None] = lambda stage: None
    usage: Usage = field(default_factory=Usage)


def check_job(job: Job) -> None:
    """Problems we can find before spending anything."""
    try:
        limit = job.profile.contract_limit(job.spec.contract)
        read_manifest(job.source, job.spec.symbol)
    except (ValueError, DataError) as e:
        raise PipelineError(str(e)) from None
    if job.spec.contracts and job.spec.contracts > limit:
        raise PipelineError(f"{job.spec.contracts} contracts is over this account's limit of {limit}.")
    if limit == 0:
        raise PipelineError(f"This account can't trade {job.spec.symbol}.")


def _smaller(spec: StrategySpec) -> StrategySpec | None:
    """The same strategy at half the size, for an honest sizing comparison."""
    if spec.risk_dollars:
        return spec.model_copy(update={"risk_dollars": spec.risk_dollars / 2})
    if spec.contracts and spec.contracts > 1:
        return spec.model_copy(update={"contracts": spec.contracts // 2})
    return None


def execute(
    job: Job,
    progress: Progress,
    make_box: BoxFactory = E2BBox,
    *,
    synthetic: pd.DataFrame | None = None,
    reviewer: Callable[[dict, Usage], dict | None] | None = None,
) -> Outcome:
    """Run one job. The demo passes made-up bars held in memory, and no reviewer, so nothing is read or sent."""
    spec, contract = job.spec, job.spec.contract
    progress.on_stage("reading_data")
    if synthetic is None:
        check_job(job)
        try:
            bars = load_bars(job.source, spec.symbol, job.start, job.end)
            data_version = read_manifest(job.source, spec.symbol)["data_version"]
        except DataError as e:
            raise PipelineError(str(e)) from None
    elif job.source == "synthetic":
        bars, data_version = synthetic, "demo"
    else:
        raise ValueError("Bars passed in directly must be synthetic")
    days = list(pd.DatetimeIndex(bars["trading_day"].unique()))
    if job.unseen_from:
        unseen_from = pd.Timestamp(job.unseen_from)
        tested = [d for d in days if d >= unseen_from]
    else:
        if len(days) < MIN_DAYS:
            raise PipelineError(f"There are only {len(days)} trading days in this period. A test needs at least {MIN_DAYS}.")
        split = len(days) - int(len(days) * UNSEEN_SHARE)
        unseen_from, tested = days[split], days[:split]
        bars = bars[bars["trading_day"] < unseen_from].reset_index(drop=True)
    if not tested:
        raise PipelineError("The days kept back for the final check are no longer in our data.")
    period = {
        "first_day": str(days[0].date()), "last_day": str(days[-1].date()), "unseen_from": str(unseen_from.date()),
        "tested_from": str(tested[0].date()), "tested_to": str(tested[-1].date()), "trading_days": len(tested),
    }  # fmt: skip

    made = make_signals(
        spec, strategy_bars(bars, spec.bar_minutes), make_box, progress.usage, progress.on_stage, code=job.code
    )

    progress.on_stage("running_evaluations")
    # Earlier days only warm up the indicators in a final check. They are never traded.
    bars = bars[bars["trading_day"] >= tested[0]].reset_index(drop=True)
    signals = made.signals[made.signals["time"] >= bars["ts"].iloc[0]]
    tested_result = run_backtest(bars, signals, contract, job.profile, spec.trade_rules(), job.costs)
    result = build_result(tested_result, tested, job.profile, contract, job.costs, made.dropped)
    smaller = _smaller(spec)
    result["half_size"] = None
    if smaller and result["trades"]:
        half = run_backtest(bars, signals, contract, job.profile, smaller.trade_rules(), job.costs)
        size = {"contracts": smaller.contracts} if smaller.contracts else {"risk_dollars": smaller.risk_dollars}
        result["half_size"] = size | verdict(half)
    result["synthetic"] = job.source == "synthetic"
    result["lookahead_checks"] = made.cuts_checked

    review = None
    if result["trades"]:
        progress.on_stage("writing_review")
        review = (reviewer or write_review)(review_facts(job, result, period), progress.usage)
    if review and job.unseen_from:
        review["next_test"] = None  # ideas taken from the unseen days would tune the strategy to them
    return Outcome(made.code, result, review, period, data_version)


def review_facts(job: Job, result: dict, period: dict) -> dict:
    """Everything the review may mention. Never raw bars or the full trade list."""
    account = {k: v for k, v in result["example_account"].items() if k not in ("trades", "days")}
    rules = job.profile.model_dump(mode="json", exclude={"id", "version", "source_url", "verified_on", "notes"})
    return {
        "prices": "SYNTHETIC random sample data" if result["synthetic"] else "real historical prices",
        "this_is": "a final check on days not used before" if job.unseen_from else "a test on historical days",
        "strategy": job.spec.model_dump(exclude={"assumptions"}),
        "evaluation_rules": rules,
        "tested_from": period["tested_from"], "tested_to": period["tested_to"],
        "example_account": account,
        **{k: result[k] for k in ("verdict", "half_size", "groups", "winners", "longest_losing_streak", "warnings")},
    }  # fmt: skip
