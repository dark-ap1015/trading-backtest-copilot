import pytest

from backend import api
from backend.auth import hash_password, verify_password
from backend.models import User

# Made by the previous Passlib code for "old-password-1". Existing accounts look like this.
PASSLIB_HASH = "$2b$12$gN37YOk/LzSo5ESIfbUxJ.qnFyp7cQR0QQygyxKIxRBAeml0H/HL6"

SIGNUP = {"username": "trader", "email": "trader@example.com", "password": "correct-horse"}
TRADE_REQUEST = {"strategy": "ORB", "ticker": "ES", "trade": {}}


def test_signup_login_and_logout(client):
    assert client.post("/auth/signup", json=SIGNUP).status_code == 200
    assert client.get("/auth/me").json()["username"] == "trader"

    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401

    wrong = client.post("/auth/login", json={"username": "trader", "password": "wrong"})
    assert wrong.status_code == 401
    right = client.post("/auth/login", json={"username": "trader", "password": SIGNUP["password"]})
    assert right.status_code == 200


def test_account_created_with_passlib_can_still_log_in(client, db):
    db.add(User(username="old", email="old@example.com", hashed_password=PASSLIB_HASH))
    db.commit()
    response = client.post("/auth/login", json={"username": "old", "password": "old-password-1"})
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
