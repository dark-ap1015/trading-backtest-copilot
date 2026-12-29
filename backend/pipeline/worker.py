"""Does runs in the background, inside the web server's process.

This is enough for one server process. Runs that a restart interrupts are marked as failed.
"""

import logging
import threading
from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.exc import DBAPIError

from backend.db import SessionLocal
from backend.engine.profiles import PropProfile
from backend.engine.trades import Costs
from backend.models import Run
from backend.pipeline import PipelineError
from backend.pipeline.run import Job, Progress, execute
from backend.pipeline.spec import StrategySpec
from backend.private_use import data_problem

logger = logging.getLogger("uvicorn.error")
_slots = threading.Semaphore(2)  # runs at the same time; the rest wait as "queued"


def _save(run_id: int, **values) -> None:
    with SessionLocal() as db:
        db.execute(update(Run).where(Run.id == run_id).values(**values))
        db.commit()


def job_for(run: Run) -> Job:
    period = run.period or {}
    final = run.kind == "final_check"
    return Job(
        spec=StrategySpec.model_validate(run.spec),
        profile=PropProfile.model_validate(run.profile),
        costs=Costs.model_validate(run.costs),
        source=run.data_source,
        start=period.get("first_day"),
        end=period.get("last_day"),
        unseen_from=period["unseen_from"] if final else None,
        code=run.code,  # set for a final check, and when unchanged rules reuse an earlier test's code
    )


def do_run(run_id: int) -> None:
    progress = Progress(on_stage=lambda stage: _save(run_id, stage=stage))
    try:
        with SessionLocal() as db:
            job = job_for(db.get(Run, run_id))
            # Checked again here: an account could have been added while the run waited.
            if problem := data_problem(db, job.source):
                raise PipelineError(problem)
        _save(run_id, status="running")
        done = execute(job, progress)
        values = dict(
            status="done", stage=None, code=done.code, result=done.result, review=done.review, period=done.period,
            engine_version=done.engine_version, data_version=done.data_version,
        )  # fmt: skip
    except PipelineError as e:
        values = dict(status="failed", error=str(e))
    except Exception:
        logger.exception("Run %s failed", run_id)
        values = dict(status="failed", error="Something went wrong on our side. Try again.")
    used = progress.usage
    _save(
        run_id, **values, input_tokens=used.input_tokens, output_tokens=used.output_tokens, finished_at=datetime.now(UTC)
    )  # fmt: skip


def _wait_and_run(run_id: int) -> None:
    with _slots:
        do_run(run_id)


def start(run_id: int) -> None:
    threading.Thread(target=_wait_and_run, args=(run_id,), daemon=True, name=f"run-{run_id}").start()


def fail_interrupted_runs() -> None:
    """Called when the server starts, so nothing looks busy forever."""
    try:
        with SessionLocal() as db:
            db.execute(
                update(Run)
                .where(Run.status.in_(["queued", "running"]))
                .values(status="failed", error="Our server restarted during this test. Run it again.", finished_at=datetime.now(UTC))
            )
            db.commit()
    except DBAPIError:
        logger.error("The database isn't ready. Start Postgres, then run: python -m alembic upgrade head")
