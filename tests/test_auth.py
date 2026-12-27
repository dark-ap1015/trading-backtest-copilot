import pytest

from backend import api
from backend.auth import hash_password, verify_password
from backend.models import User
from backend.rate_limit import RateLimiter

# Made by the previous Passlib code for "old-password-1". Existing accounts look like this.
PASSLIB_HASH = "$2b$12$gN37YOk/LzSo5ESIfbUxJ.qnFyp7cQR0QQygyxKIxRBAeml0H/HL6"

SIGNUP = {"email": "trader@example.com", "password": "correct-horse"}
TRADE_REQUEST = {"strategy": "ORB", "ticker": "ES", "trade": {}}


def test_signup_login_and_logout(client):
    assert client.post("/auth/signup", json=SIGNUP).status_code == 200
    assert client.get("/auth/me").json()["email"] == "trader@example.com"

    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/login", json=SIGNUP).status_code == 200


def test_email_ignores_capitals_and_spaces(client, db):
    client.post("/auth/signup", json={**SIGNUP, "email": "  Trader@Example.COM "})
    assert db.query(User).one().email == "trader@example.com"
    assert client.post("/auth/signup", json=SIGNUP).status_code == 409
    assert client.post("/auth/login", json={**SIGNUP, "email": "TRADER@example.com"}).status_code == 200


def test_wrong_password_and_unknown_email_look_the_same(client):
    client.post("/auth/signup", json=SIGNUP)
    wrong = client.post("/auth/login", json={**SIGNUP, "password": "not-it"})
    unknown = client.post("/auth/login", json={**SIGNUP, "email": "nobody@example.com"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_signup_needs_ten_characters(client):
    assert client.post("/auth/signup", json={**SIGNUP, "password": "nine-char"}).status_code == 422


@pytest.mark.parametrize("choice", [True, False])
def test_product_updates_are_opt_in(client, db, choice):
    client.post("/auth/signup", json=SIGNUP | ({"marketing_opt_in": True} if choice else {}))
    assert db.query(User).one().marketing_opt_in is choice


def test_repeated_wrong_passwords_are_blocked(client):
    client.post("/auth/signup", json=SIGNUP)
    wrong = {**SIGNUP, "password": "not-it"}
    assert [client.post("/auth/login", json=wrong).status_code for _ in range(8)] == [401] * 8

    blocked = client.post("/auth/login", json=SIGNUP)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    # Other accounts on the same network still work.
    assert client.post("/auth/login", json={**wrong, "email": "other@example.com"}).status_code == 401


def test_signups_are_limited(client):
    codes = [
        client.post("/auth/signup", json={**SIGNUP, "email": f"t{i}@example.com"}).status_code for i in range(11)
    ]
    assert codes == [200] * 10 + [429]


def test_rate_limit_expires(monkeypatch):
    now = 1000.0
    monkeypatch.setattr("backend.rate_limit.time.monotonic", lambda: now)
    limiter = RateLimiter(limit=1, window_seconds=60)
    limiter.record("a")
    assert limiter.retry_after("a") == 60
    now += 61
    assert limiter.retry_after("a") == 0


def test_account_created_with_passlib_can_still_log_in(client, db):
    db.add(User(username="old", email="old@example.com", hashed_password=PASSLIB_HASH))
    db.commit()
    response = client.post("/auth/login", json={"email": "old@example.com", "password": "old-password-1"})
    assert response.status_code == 200


@pytest.mark.parametrize("password", ["a" * 100, "é" * 60, "a" * 71 + "é"])
def test_passwords_over_the_bcrypt_limit(password):
    assert verify_password(password, hash_password(password))


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/trade-commentary", TRADE_REQUEST),
        ("POST", "/backtest", {"strategy": "x", "ticker": "ES", "start": "a", "end": "b"}),
        ("POST", "/correlation", {"strategy": "x", "tickers": ["ES", "NQ"], "start": "a", "end": "b"}),
        ("GET", "/backtest/history", None),
        ("GET", "/backtest/1", None),
    ],
)
def test_requires_login(client, monkeypatch, method, path, body):
    def fail(*args, **kwargs):
        raise AssertionError("called Claude without a logged-in user")

    monkeypatch.setattr(api, "explain_trade", fail)
    monkeypatch.setattr(api, "classify_strategy", fail)
    assert client.request(method, path, json=body).status_code == 401


def test_trade_commentary_works_when_logged_in(client, monkeypatch):
    monkeypatch.setattr(api, "explain_trade", lambda *args: "Good entry.")
    client.post("/auth/signup", json=SIGNUP)
    response = client.post("/trade-commentary", json=TRADE_REQUEST)
    assert response.json() == {"commentary": "Good entry."}


@pytest.mark.parametrize(("origin", "allowed"), [("http://localhost:5173", True), ("https://evil.example", False)])
def test_cors(client, origin, allowed):
    response = client.get("/auth/me", headers={"Origin": origin})
    assert (response.headers.get("access-control-allow-origin") == origin) is allowed
