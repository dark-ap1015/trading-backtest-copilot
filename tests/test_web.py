import logging

import pytest
from starlette.requests import Request

from backend import web
from backend.settings import settings

SIGNUP = {"email": "trader@example.com", "password": "correct-horse"}


def request(forwarded: str | None):
    headers = [] if forwarded is None else [(b"x-forwarded-for", forwarded.encode())]
    return Request({"type": "http", "headers": headers, "client": ("10.0.0.1", 1)})


@pytest.mark.parametrize(
    ("hops", "header", "expected"),
    [
        (0, "1.2.3.4", "10.0.0.1"),  # no proxy trusted, so the header is ignored
        (1, "6.6.6.6, 1.2.3.4", "1.2.3.4"),  # the left side can be faked
        (2, "6.6.6.6, 1.2.3.4, 10.0.0.9", "1.2.3.4"),
        (1, None, "10.0.0.1"),
    ],
)
def test_the_visitor_address(monkeypatch, hops, header, expected):
    monkeypatch.setattr(settings, "proxy_hops", hops)
    assert web.client_ip(request(header)) == expected


def test_the_login_cookie_expires_and_is_hidden_from_scripts(client):
    cookie = client.post("/auth/signup", json=SIGNUP).headers["set-cookie"].lower()
    assert f"max-age={14 * 24 * 60 * 60}" in cookie
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_health_and_safety_headers(client):
    reply = client.get("/health")
    assert reply.json() == {"status": "ok"}
    assert reply.headers["x-content-type-options"] == "nosniff"
    assert reply.headers["x-frame-options"] == "DENY"
    assert reply.headers["cache-control"] == "no-store"


def test_error_alerts_send_one_line_and_not_too_often(monkeypatch):
    sent = []
    handler = web.ErrorAlerts("https://hooks.example/x")
    monkeypatch.setattr(handler, "_send", sent.append)
    monkeypatch.setattr(web.threading, "Thread", lambda target, args, daemon: type("T", (), {"start": lambda self: target(*args)})())
    record = logging.LogRecord("x", logging.ERROR, "", 0, "Run %s failed\nprivate detail", (7,), None)
    handler.handle(record)
    handler.handle(record)
    assert sent == ["Server error: Run 7 failed"]
