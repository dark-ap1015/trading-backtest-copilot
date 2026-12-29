"""Routes for the prop firm tester: read a strategy, confirm it, run it, check on it."""

from datetime import UTC, date, datetime, timedelta

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.db import get_db
from backend.engine.contracts import CONTRACTS
from backend.engine.profiles import PropProfile, all_presets, public_presets
from backend.engine.sessions import EASTERN
from backend.engine.trades import Costs
from backend.market_data import DataError
from backend.market_data.bars_view import trade_window
from backend.market_data.store import read_manifest
from backend.models import DeletedUsage, Run, StrategyDraft, User
from backend.pipeline import PipelineError, worker
from backend.pipeline.llm import Usage
from backend.pipeline.parser import Answer, parse_strategy
from backend.pipeline.run import check_job
from backend.pipeline.spec import ParsedStrategy, StrategySpec
from backend.private_use import data_problem
from backend.settings import settings

router = APIRouter()

# The engine handles these itself, so changing them can't change which signals are right.
_ENGINE_ONLY = {
    "name", "assumptions", "contracts", "risk_dollars", "max_trades_per_day", "flat_by_et",
    "breakeven_after_points", "breakeven_after_r", "trail_points", "trail_after_points",
}  # fmt: skip


def _presets() -> dict[str, PropProfile]:
    """Unverified presets are for development only."""
    return public_presets() if settings.environment == "production" else all_presets()


def _today():
    return datetime.now(UTC) - timedelta(days=1)


def _lock(db: Session, user: User) -> None:
    """Handle one request at a time for each user, so two quick clicks can't pass a limit together."""
    db.execute(select(User.id).where(User.id == user.id).with_for_update())


def _runs_used(db: Session, user: User | None = None) -> int:
    """Runs in the last 24 hours, for one user or everyone. One that failed before using any AI doesn't count."""
    counted = or_(Run.status != "failed", Run.output_tokens > 0)
    query = select(func.count()).select_from(Run).where(Run.created_at >= _today(), counted)
    if user is not None:
        return db.scalar(query.where(Run.user_id == user.id))
    return db.scalar(query) + _deleted(db, "run")


def _deleted(db: Session, kind: str) -> int:
    """Today's usage by accounts that have since been deleted."""
    where = (DeletedUsage.kind == kind, DeletedUsage.created_at >= _today())
    return db.scalar(select(func.count()).select_from(DeletedUsage).where(*where))


def _check_approved(user: User) -> None:
    if not user.approved:
        raise HTTPException(403, "You're on the waitlist. You can run tests once your account is approved.")


def _runs_left(db: Session, user: User) -> int:
    if not settings.new_tests_enabled:
        return 0
    return max(0, min(settings.runs_per_day - _runs_used(db, user), settings.runs_per_day_total - _runs_used(db)))


def _check_data(db: Session, source: str) -> None:
    """Refuse to use or show real data that the licence doesn't cover here."""
    if problem := data_problem(db, source):
        raise HTTPException(403, problem)


def _check_switch() -> None:
    if not settings.new_tests_enabled:
        raise HTTPException(503, "New tests are paused for now. Your saved tests are still here.")


@router.get("/setup")
def setup(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """What the builder needs before a strategy is written."""
    markets = []
    for symbol, contract in CONTRACTS.items():
        try:
            manifest = read_manifest(settings.market_data_source, symbol)
        except DataError:
            continue
        markets.append({"symbol": symbol, "name": contract.name, **{k: manifest[k] for k in ("first_day", "last_day")}})
    return {
        "presets": [p.model_dump(mode="json") for p in _presets().values()],
        "markets": markets,
        "synthetic_prices": settings.market_data_source == "synthetic",
        "runs_left_today": _runs_left(db, user),
    }


class ParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1, max_length=4000)
    answers: list[Answer] = Field(default=[], max_length=12)


@router.post("/strategies/parse", response_model=ParsedStrategy)
def parse(req: ParseRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _check_approved(user)
    _check_switch()
    _lock(db, user)
    everyone = db.scalar(select(func.count()).select_from(StrategyDraft).where(StrategyDraft.created_at >= _today()))
    if everyone + _deleted(db, "draft") >= settings.drafts_per_day_total:
        raise HTTPException(429, "We've reached today's limit for all users. Try again tomorrow.")
    used = db.scalar(
        select(func.count())
        .select_from(StrategyDraft)
        .where(StrategyDraft.user_id == user.id, StrategyDraft.created_at >= _today())
    )
    if used >= settings.drafts_per_day:
        raise HTTPException(429, "You've reached today's limit for reading strategies. Try again tomorrow.")
    draft = StrategyDraft(user_id=user.id, description=req.description)
    db.add(draft)
    db.commit()  # counted before the call, and no lock is held while Claude works

    usage = Usage()
    try:
        parsed = parse_strategy(req.description, req.answers, usage)
        draft.result = parsed.model_dump(mode="json")
    except PipelineError as e:
        raise HTTPException(502, str(e)) from None
    finally:
        draft.input_tokens, draft.output_tokens = usage.input_tokens, usage.output_tokens
        db.commit()
    return parsed


class RunRequest(BaseModel):
    """Everything here is what the user saw and confirmed."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1, max_length=4000)
    spec: StrategySpec
    confirmed: bool
    preset_id: str | None = None
    custom_profile: PropProfile | None = None
    commission_dollars: float = Field(ge=0, le=100, description="Per contract, per side, with all fees")
    slippage_ticks: int = Field(default=1, ge=0, le=100)
    start: date | None = None
    end: date | None = None
    based_on: int | None = None  # an earlier test this one was copied from


def _reusable_code(req: RunRequest, user: User, db: Session) -> str | None:
    """Reuse an earlier test's signal code when the entry rules haven't changed, so only the change is compared."""
    if req.based_on is None:
        return None
    parent = _own_run(req.based_on, user, db)
    if parent.status != "done" or parent.data_source != settings.market_data_source:
        return None
    wanted = req.spec.model_dump(mode="json", exclude=_ENGINE_ONLY)
    same = StrategySpec.model_validate(parent.spec).model_dump(mode="json", exclude=_ENGINE_ONLY) == wanted
    return parent.code if same else None


def _profile(req: RunRequest) -> PropProfile:
    if (req.preset_id is None) == (req.custom_profile is None):
        raise HTTPException(422, "Choose either a preset or custom account rules.")
    if req.custom_profile:
        # Edited rules are never shown as a firm's own.
        return req.custom_profile.model_copy(update={"id": "custom", "firm": "Custom", "verified_on": None})
    if req.preset_id not in _presets():
        raise HTTPException(422, "That preset isn't available. Choose another or enter custom rules.")
    return _presets()[req.preset_id]


def _add_run(db: Session, user: User, run: Run) -> dict:
    _check_approved(user)
    _check_switch()
    _check_data(db, run.data_source)
    _lock(db, user)
    if db.scalar(select(Run.id).where(Run.user_id == user.id, Run.status.in_(["queued", "running"])).limit(1)):
        raise HTTPException(409, "You already have a test running. Wait for it to finish.")
    if _runs_used(db, user) >= settings.runs_per_day:
        raise HTTPException(429, f"You've used your {settings.runs_per_day} tests for today. Try again tomorrow.")
    if _runs_used(db) >= settings.runs_per_day_total:
        raise HTTPException(429, "We've reached today's limit for all users. Try again tomorrow.")
    try:
        check_job(worker.job_for(run))
    except PipelineError as e:
        raise HTTPException(422, str(e)) from None
    db.add(run)
    db.commit()
    worker.start(run.id)
    return {"id": run.id, "status": run.status}


@router.post("/runs", status_code=202)
def create_run(req: RunRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not req.confirmed:
        raise HTTPException(422, "Check and confirm the rules before running a test.")
    costs = Costs(commission_cents=round(req.commission_dollars * 100), slippage_ticks=req.slippage_ticks)
    period = {"first_day": req.start and str(req.start), "last_day": req.end and str(req.end)}
    run = Run(
        user_id=user.id, kind="test", status="queued", description=req.description, spec=req.spec.model_dump(mode="json"),
        profile=_profile(req).model_dump(mode="json"), costs=costs.model_dump(), period=period,
        data_source=settings.market_data_source, code=_reusable_code(req, user, db),
    )  # fmt: skip
    return _add_run(db, user, run)


def _own_run(run_id: int, user: User, db: Session) -> Run:
    run = db.scalar(select(Run).where(Run.id == run_id, Run.user_id == user.id))
    if run is None:
        raise HTTPException(404, "We couldn't find that test.")
    return run


@router.post("/runs/{run_id}/final-check", status_code=202)
def final_check(run_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Run accepted code once on the most recent days, which were kept back."""
    parent = _own_run(run_id, user, db)
    if parent.kind != "test" or parent.status != "done":
        raise HTTPException(409, "Only a finished test can have a final check.")
    done = select(Run.id).where(Run.parent_id == parent.id, Run.status != "failed").limit(1)
    if db.scalar(done):
        raise HTTPException(409, "You've already used this test's final check. Those days are no longer unseen.")
    copied = ("description", "spec", "profile", "costs", "period", "code", "data_source")
    run = Run(
        user_id=user.id, parent_id=parent.id, kind="final_check", status="queued",
        **{name: getattr(parent, name) for name in copied},
    )  # fmt: skip
    return _add_run(db, user, run)


def _summary(run: Run) -> dict:
    return {
        "id": run.id, "kind": run.kind, "parent_id": run.parent_id, "status": run.status, "stage": run.stage,
        "error": run.error, "name": run.spec["name"], "symbol": run.spec["symbol"], "account": run.profile["label"],
        "verdict": run.result["verdict"] if run.result else None, "synthetic_prices": run.data_source == "synthetic",
        "created_at": run.created_at, "finished_at": run.finished_at,
    }  # fmt: skip


@router.get("/runs")
def list_runs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    runs = db.scalars(select(Run).where(Run.user_id == user.id).order_by(Run.id.desc()).limit(100))
    # A verdict is a result, so it is left out when its data can't be shown.
    return [_summary(run) | ({"verdict": None} if data_problem(db, run.data_source) else {}) for run in runs]


@router.get("/runs/{run_id}")
def get_run(run_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run = _own_run(run_id, user, db)
    _check_data(db, run.data_source)
    names = ("description", "spec", "profile", "costs", "period", "code", "result", "review", "engine_version", "data_version")
    return _summary(run) | {name: getattr(run, name) for name in names}


@router.get("/runs/{run_id}/chart")
def trade_chart(run_id: int, trade: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Price bars around one trade of a finished test."""
    run = _own_run(run_id, user, db)
    if run.status != "done":
        raise HTTPException(409, "This test has no trades to show yet.")
    rows = run.result["trades"]
    if not 1 <= trade <= len(rows):
        raise HTTPException(404, "We couldn't find that trade.")
    _check_data(db, run.data_source)
    try:
        if read_manifest(run.data_source, run.spec["symbol"])["data_version"] != run.data_version:
            raise HTTPException(409, "Our price data has changed since this test, so its chart can't be shown.")
        row = rows[trade - 1]
        entry, leave = (pd.Timestamp(row[k]).tz_localize(EASTERN) for k in ("entry_time", "exit_time"))
        return trade_window(run.data_source, run.spec["symbol"], run.spec["bar_minutes"], entry, leave)
    except DataError as e:
        raise HTTPException(409, str(e)) from None
