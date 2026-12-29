from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from backend.accounts import delete_account, has_running_test
from backend.auth import NormalizedEmail, authenticate, create_user, get_current_user, get_user_by_email, verify_password
from backend.db import SessionLocal, get_db
from backend.mail import send_waitlisted
from backend.models import Backtest, User
from backend.pipeline import worker
from backend.private_use import data_problem
from backend.rate_limit import login_failures_by_account, login_failures_by_ip, signup_emails, signups_by_ip
from backend.runs_api import router as runs_router
from backend.settings import settings
from backend.web import client_ip, security_headers, start_error_alerts


def check_private_use() -> None:
    """Refuse to start when real data is set up in a way the licence doesn't cover."""
    if settings.market_data_source != "databento" and not settings.private_use_data:
        return
    with SessionLocal() as db:
        problem = data_problem(db, "databento")
    if problem:
        raise RuntimeError(problem)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    start_error_alerts()
    check_private_use()
    worker.fail_interrupted_runs()
    yield


# The interactive documentation is for development only.
_docs = {"docs_url": None, "redoc_url": None, "openapi_url": None} if settings.environment == "production" else {}
app = FastAPI(lifespan=lifespan, **_docs)
app.include_router(runs_router)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    same_site="lax",
    https_only=settings.secure_cookies,
    max_age=settings.session_days * 24 * 60 * 60,  # from login; the server rejects older cookies too
)
app.middleware("http")(security_headers)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class SignupRequest(BaseModel):
    email: NormalizedEmail
    password: str = Field(min_length=10, max_length=200)
    marketing_opt_in: bool = False


class LoginRequest(BaseModel):
    email: NormalizedEmail
    password: str = Field(max_length=200)


class UserResponse(BaseModel):
    id: int
    email: str
    approved: bool
    email_updates: bool  # whether this server sends waitlist emails
    signups: str


def _account(user: User) -> UserResponse:
    return UserResponse(
        id=user.id, email=user.email, approved=user.approved,
        email_updates=settings.email_enabled, signups=settings.signup_mode,
    )


def _reject_if_limited(retry_after: int) -> None:
    if retry_after:
        minutes = -(-retry_after // 60)
        raise HTTPException(
            status_code=429,
            detail=f"Too many attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
            headers={"Retry-After": str(retry_after)},
        )


@app.get("/health")
def health(db: Session = Depends(get_db)):
    """For an uptime monitor. Fails when the database can't be reached."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ok"}


@app.get("/auth/options")
def auth_options():
    """Public: what the pages need to know before anyone logs in."""
    return {"signups": settings.signup_mode}


@app.post("/auth/signup", response_model=UserResponse)
def signup(req: SignupRequest, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    if settings.signup_mode == "closed":
        raise HTTPException(status_code=403, detail="Sign-ups are closed.")
    ip = client_ip(request)
    _reject_if_limited(signups_by_ip.retry_after(ip))
    signups_by_ip.record(ip)

    taken = HTTPException(status_code=409, detail="An account with this email already exists. Log in instead.")
    if get_user_by_email(db, req.email):
        raise taken
    try:
        user = create_user(db, req.email, req.password, req.marketing_opt_in, approved=settings.signup_mode != "waitlist")
    except IntegrityError:  # someone signed up with this email a moment ago
        db.rollback()
        raise taken from None

    request.session["user_id"] = user.id
    if not user.approved and settings.email_enabled and not signup_emails.retry_after("all"):
        signup_emails.record("all")
        background.add_task(send_waitlisted, user.email)  # sent after the reply, so sign up stays quick
    return _account(user)


@app.post("/auth/login", response_model=UserResponse)
def login(req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    account = f"{ip}|{req.email}"
    _reject_if_limited(max(login_failures_by_account.retry_after(account), login_failures_by_ip.retry_after(ip)))

    user = authenticate(db, req.email, req.password)
    if user is None:
        login_failures_by_account.record(account)
        login_failures_by_ip.record(ip)
        raise HTTPException(status_code=401, detail="That email and password don't match. Try again.")

    login_failures_by_account.reset(account)
    request.session["user_id"] = user.id
    return _account(user)


@app.post("/auth/logout")
def logout(request: Request):
    request.session.clear()
    return {"message": "Logged out"}


@app.get("/auth/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user)):
    return _account(user)


class DeleteAccountRequest(BaseModel):
    password: str = Field(max_length=200)


@app.delete("/auth/account")
def remove_account(
    req: DeleteAccountRequest, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Permanently deletes the account. The password is asked again, so an open laptop isn't enough."""
    key = f"delete|{user.id}"
    _reject_if_limited(login_failures_by_account.retry_after(key))
    if not verify_password(req.password, user.hashed_password):
        login_failures_by_account.record(key)
        raise HTTPException(status_code=403, detail="That password isn't right. Nothing was deleted.")
    if has_running_test(db, user):
        raise HTTPException(status_code=409, detail="A test is still running. Delete your account when it has finished.")
    delete_account(db, user)
    request.session.clear()
    return {"message": "Account deleted"}


# Backtests saved by the old stock backtester. They used different maths, so they are read-only.


def _legacy(b: Backtest) -> dict:
    return {
        "id": b.id, "strategy": b.strategy, "ticker": b.ticker, "start_date": b.start_date,
        "end_date": b.end_date, "created_at": b.created_at.isoformat(),
    }  # fmt: skip


@app.get("/backtest/history")
def legacy_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Backtest).filter(Backtest.user_id == user.id).order_by(Backtest.created_at.desc()).all()
    return [_legacy(b) for b in rows]


@app.get("/backtest/{backtest_id}")
def legacy_backtest(backtest_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    b = db.query(Backtest).filter(Backtest.id == backtest_id, Backtest.user_id == user.id).first()
    if not b:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return _legacy(b) | {"stats": b.stats, "explanation": b.explanation, "trades": b.trades}
