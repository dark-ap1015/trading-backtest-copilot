"""Closed sign-ups, the owner's account command, private use of real data, and what a stranger can reach."""

import getpass
import sys
import warnings

import pytest
from fastapi.routing import APIRoute

from backend import users
from backend.api import app, check_private_use
from backend.models import Run, User
from backend.pipeline import worker
from backend.settings import settings
from tests.pipeline_helpers import GOOD_CODE, REVIEW, FakeClaude, fenced
from tests.test_pipeline import prices  # noqa: F401  (a fixture)
from tests.test_runs_api import REQUEST, sign_up, waiting  # noqa: F401  (a fixture)

PASSWORD = "long enough password"
SIGNUP = {"email": "stranger@example.com", "password": PASSWORD}


def test_closed_sign_ups_are_refused_by_the_server(client, db, monkeypatch):
    monkeypatch.setattr(settings, "signups", "closed")
    assert client.get("/auth/options").json() == {"signups": "closed"}
    assert client.post("/auth/signup", json=SIGNUP).status_code == 403
    assert db.query(User).count() == 0


def test_existing_accounts_still_log_in_when_sign_ups_close(client, monkeypatch):
    sign_up(client)
    client.post("/auth/logout")
    monkeypatch.setattr(settings, "signups", "closed")
    reply = client.post("/auth/login", json={"email": "a@example.com", "password": PASSWORD})
    assert (reply.status_code, reply.json()["approved"], reply.json()["signups"]) == (200, True, "closed")


@pytest.fixture
def terminal(monkeypatch):
    """A terminal where the password is typed hidden. Set .typed to what is typed."""

    class Terminal:
        typed = [PASSWORD, PASSWORD]
        asked = 0

    def ask(prompt):
        Terminal.asked += 1
        return Terminal.typed[Terminal.asked - 1]

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(getpass, "getpass", ask)
    return Terminal


def test_the_owner_can_make_an_account_while_sign_ups_are_closed(client, db, terminal, monkeypatch, capsys, caplog):
    monkeypatch.setattr(settings, "signups", "closed")
    assert users.main(["create", " Me@Example.com "]) == 0
    assert db.query(User).one().approved
    assert client.post("/auth/login", json={"email": "me@example.com", "password": PASSWORD}).status_code == 200
    out = capsys.readouterr()
    assert PASSWORD not in out.out + out.err + caplog.text


@pytest.mark.parametrize(
    "arguments",
    [["me@example.com", "hunter2-secret"], ["me@example.com", "--password", "hunter2-secret"],
     ["me@example.com", "--password=hunter2-secret"], ["--password", "hunter2-secret", "me@example.com"],
     ["hunter2-secret"]],
)  # fmt: skip
def test_a_password_in_the_command_is_refused_and_never_repeated(db, terminal, capsys, caplog, arguments):
    assert users.main(["create", *arguments]) != 0
    out = capsys.readouterr()
    assert "hunter2" not in out.out + out.err + caplog.text
    assert terminal.asked == 0 and db.query(User).count() == 0


@pytest.mark.parametrize("typed", [["short", "short"], [PASSWORD, "something else entirely"], ["x" * 201] * 2])
def test_a_bad_password_makes_no_account(db, terminal, typed):
    terminal.typed = typed
    assert users.main(["create", "me@example.com"]) == 1
    assert db.query(User).count() == 0


def test_no_account_if_the_password_cannot_be_hidden(db, terminal, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)  # piped in
    assert users.main(["create", "me@example.com"]) == 1

    def echoes(prompt):
        warnings.warn("Can not control echo on the terminal.", getpass.GetPassWarning, stacklevel=1)
        return PASSWORD

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(getpass, "getpass", echoes)
    assert users.main(["create", "me@example.com"]) == 1
    assert db.query(User).count() == 0


@pytest.fixture
def private(monkeypatch):
    """A production server set up for the owner's own use of real data."""

    def turn_on():
        monkeypatch.setattr(settings, "environment", "production")
        monkeypatch.setattr(settings, "market_data_source", "databento")
        monkeypatch.setattr(settings, "private_use_data", True)
        monkeypatch.setattr(settings, "signups", "closed")

    return turn_on


def add_account(db, email):
    db.add(User(email=email, hashed_password="x"))
    db.commit()


def test_the_server_starts_in_private_use_with_exactly_one_account(db, private):
    private()
    with pytest.raises(RuntimeError, match="There are 0"):
        check_private_use()
    add_account(db, "me@example.com")
    check_private_use()
    add_account(db, "other@example.com")
    with pytest.raises(RuntimeError, match="There are 2"):
        check_private_use()


@pytest.mark.parametrize(
    ("change", "problem"), [({"private_use_data": False}, "switched off"), ({"signups": "waitlist"}, "sign-ups must be closed")]
)
def test_the_server_refuses_to_start_otherwise(db, private, monkeypatch, change, problem):
    private()
    add_account(db, "me@example.com")
    for name, value in change.items():
        monkeypatch.setattr(settings, name, value)
    if not change.get("private_use_data", True):
        monkeypatch.setattr(settings, "market_data_source", "databento")
    with pytest.raises(RuntimeError, match=problem):
        check_private_use()


def test_synthetic_data_and_your_own_computer_are_not_restricted(db, monkeypatch):
    check_private_use()
    monkeypatch.setattr(settings, "market_data_source", "databento")  # development
    check_private_use()


def test_a_second_account_stops_real_tests_and_hides_real_results(client, waiting, db, private, monkeypatch):  # noqa: F811
    # A finished test that stands in for one on real data.
    FakeClaude(fenced(GOOD_CODE), REVIEW).install(monkeypatch)
    run_id = client.post("/runs", json=REQUEST).json()["id"]
    worker.do_run(run_id)
    queued = client.post("/runs", json=REQUEST).json()["id"]
    db.query(Run).update({"data_source": "databento"})
    db.commit()
    private()
    monkeypatch.setattr(settings, "market_data_source", "synthetic")  # the old real tests are still there

    assert client.get(f"/runs/{run_id}").status_code == 200
    add_account(db, "other@example.com")
    for path in (f"/runs/{run_id}", f"/runs/{run_id}/chart?trade=1"):
        assert client.get(path).status_code == 403, path
    assert [r["verdict"] for r in client.get("/runs").json()] == [None, None]
    assert client.post(f"/runs/{run_id}/final-check").status_code == 403

    worker.do_run(queued)  # refused before reading data or calling anything
    run = db.get(Run, queued)
    db.refresh(run)
    assert (run.status, run.output_tokens) == ("failed", 0)
    assert "exactly one account" in run.error


# The only routes a logged-out visitor may use. None of them returns prices or results.
PUBLIC = {("GET", "/health"), ("GET", "/auth/options"), ("POST", "/auth/signup"), ("POST", "/auth/login"), ("POST", "/auth/logout")}


def all_routes(routes):
    for route in routes:
        if isinstance(route, APIRoute):
            yield from ((method, route.path) for method in route.methods)
        elif inner := getattr(route, "original_router", None):  # an included router
            yield from all_routes(inner.routes)


def test_every_other_route_needs_a_login(client):
    routes = set(all_routes(app.routes))
    assert {("GET", "/runs/{run_id}/chart"), ("GET", "/backtest/{backtest_id}")} <= routes  # the walk found them
    for method, path in sorted(routes - PUBLIC):
        url = path.replace("{run_id}", "1").replace("{backtest_id}", "1")
        assert client.request(method, url).status_code == 401, f"{method} {path}"
