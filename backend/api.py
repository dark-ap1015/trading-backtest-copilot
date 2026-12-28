from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from backend.auth import NormalizedEmail, authenticate, create_user, get_current_user, get_user_by_email
from backend.db import get_db
from backend.models import Backtest, User
from backend.pipeline import worker
from backend.rate_limit import login_failures_by_account, login_failures_by_ip, signups_by_ip
from backend.runs_api import router as runs_router
from backend.settings import settings


@asynccontextmanager
async def lifespan(_app: FastAPI):
    worker.fail_interrupted_runs()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(runs_router)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    same_site="lax",
    https_only=settings.secure_cookies,
)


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


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _reject_if_limited(retry_after: int) -> None:
    if retry_after:
        minutes = -(-retry_after // 60)
        raise HTTPException(
            status_code=429,
            detail=f"Too many attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
            headers={"Retry-After": str(retry_after)},
        )


@app.post("/auth/signup", response_model=UserResponse)
def signup(req: SignupRequest, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    _reject_if_limited(signups_by_ip.retry_after(ip))
    signups_by_ip.record(ip)

    taken = HTTPException(status_code=409, detail="An account with this email already exists. Log in instead.")
    if get_user_by_email(db, req.email):
        raise taken
    try:
        user = create_user(db, req.email, req.password, req.marketing_opt_in)
    except IntegrityError:  # someone signed up with this email a moment ago
        db.rollback()
        raise taken from None

    request.session["user_id"] = user.id
    return UserResponse(id=user.id, email=user.email)


@app.post("/auth/login", response_model=UserResponse)
def login(req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    account = f"{ip}|{req.email}"
    _reject_if_limited(max(login_failures_by_account.retry_after(account), login_failures_by_ip.retry_after(ip)))

    user = authenticate(db, req.email, req.password)
    if user is None:
        login_failures_by_account.record(account)
        login_failures_by_ip.record(ip)
        raise HTTPException(status_code=401, detail="That email and password don't match. Try again.")

    login_failures_by_account.reset(account)
    request.session["user_id"] = user.id
    return UserResponse(id=user.id, email=user.email)


@app.post("/auth/logout")
def logout(request: Request):
    request.session.clear()
    return {"message": "Logged out"}


@app.get("/auth/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user)):
    return UserResponse(id=user.id, email=user.email)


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
