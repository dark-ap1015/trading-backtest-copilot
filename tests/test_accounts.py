import pytest

from backend import users
from backend.db import SessionLocal
from backend.models import Backtest, DeletedUsage, Run, StrategyDraft, User
from backend.pipeline import worker
from backend.settings import settings
from tests.pipeline_helpers import GOOD_CODE, READY, REVIEW, FakeClaude, fenced
from tests.test_pipeline import prices  # noqa: F401  (a fixture)
from tests.test_runs_api import REQUEST, sign_up, waiting  # noqa: F401  (a fixture)

PASSWORD = "long enough password"


def remove(client, password=PASSWORD):
    return client.request("DELETE", "/auth/account", json={"password": password})


def test_a_waiting_account_cannot_use_the_ai_until_approved(client, waiting, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(settings, "signups", "waitlist")
    sign_up(client, "new@example.com")
    assert client.get("/auth/me").json()["approved"] is False
    assert client.post("/strategies/parse", json={"description": "x"}).status_code == 403
    assert client.post("/runs", json=REQUEST).status_code == 403

    assert users.main(["waiting"]) == 0
    assert "new@example.com" in capsys.readouterr().out
    monkeypatch.setattr("builtins.input", lambda question: "y")
    assert users.main(["approve", "NEW@example.com"]) == 0
    assert users.main(["approve", "nobody@example.com"]) == 1

    FakeClaude(READY).install(monkeypatch)
    assert client.post("/strategies/parse", json={"description": "x"}).status_code == 200
    assert client.post("/runs", json=REQUEST).status_code == 202


def test_deleting_an_account_removes_only_that_persons_data(client, waiting, db, monkeypatch):  # noqa: F811
    sign_up(client, "keep@example.com")
    client.post("/runs", json=REQUEST)

    sign_up(client, "go@example.com")
    FakeClaude(READY, fenced(GOOD_CODE), REVIEW, REVIEW).install(monkeypatch)
    client.post("/strategies/parse", json={"description": "x"})
    run_id = client.post("/runs", json=REQUEST).json()["id"]
    worker.do_run(run_id)
    final_id = client.post(f"/runs/{run_id}/final-check").json()["id"]
    assert remove(client).status_code == 409  # still running
    worker.do_run(final_id)
    gone = db.query(User).filter_by(email="go@example.com").one().id
    db.add(Backtest(user_id=gone, strategy="s", ticker="ES", start_date="a", end_date="b", stats="", explanation="",
                    equity_curve=[], trades=[], classifier={}))  # fmt: skip
    db.commit()

    assert remove(client, "wrong password").status_code == 403
    assert db.query(Run).filter_by(user_id=gone).count() == 2
    assert remove(client).status_code == 200
    db.expire_all()
    assert client.get("/auth/me").status_code == 401
    assert [u.email for u in db.query(User)] == ["a@example.com", "keep@example.com"]  # a@ is from the fixture
    for table in (Run, StrategyDraft, Backtest):
        assert db.query(table).filter_by(user_id=gone).count() == 0
    assert db.query(Run).count() == 1
    assert sorted(row.kind for row in db.query(DeletedUsage)) == ["draft", "run", "run"]


def test_deleting_an_account_does_not_reset_the_shared_limit(client, waiting, db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "runs_per_day_total", 1)
    FakeClaude(fenced(GOOD_CODE), REVIEW).install(monkeypatch)
    worker.do_run(client.post("/runs", json=REQUEST).json()["id"])
    assert remove(client).status_code == 200
    sign_up(client, "again@example.com")
    assert client.post("/runs", json=REQUEST).status_code == 429


def test_deleting_needs_a_signed_in_user(client):
    assert remove(client).status_code == 401


@pytest.mark.parametrize("answer", ["", "n", "no", "yess", None])
def test_approval_shows_the_address_and_needs_a_yes(client, monkeypatch, capsys, answer):
    monkeypatch.setattr(settings, "signups", "waitlist")
    sign_up(client, "new@example.com")

    def reply(question):
        assert "new@example.com  signed up" in capsys.readouterr().out  # shown before asking
        if answer is None:
            raise EOFError
        return answer

    monkeypatch.setattr("builtins.input", reply)
    assert users.main(["approve", "new@example.com"]) == 0
    assert "Not approved" in capsys.readouterr().out
    assert client.get("/auth/me").json()["approved"] is False


def test_approving_an_approved_account_asks_nothing(client, monkeypatch, capsys):
    sign_up(client, "in@example.com")
    monkeypatch.setattr("builtins.input", lambda question: pytest.fail("should not ask"))
    assert users.main(["approve", "in@example.com"]) == 0
    assert "already approved" in capsys.readouterr().out


def test_a_waiting_account_cannot_run_a_final_check(client, waiting, monkeypatch):  # noqa: F811
    FakeClaude(fenced(GOOD_CODE), REVIEW).install(monkeypatch)
    sign_up(client, "w@example.com")
    run_id = client.post("/runs", json=REQUEST).json()["id"]
    worker.do_run(run_id)
    with SessionLocal() as db:  # back on the waitlist, with a finished test
        db.query(User).filter_by(email="w@example.com").update({"approved": False})
        db.commit()
    assert client.post(f"/runs/{run_id}/final-check").status_code == 403


def test_a_waiting_account_can_delete_itself(client, db, monkeypatch):
    monkeypatch.setattr(settings, "signups", "waitlist")
    sign_up(client, "w@example.com")
    assert remove(client).status_code == 200
    assert db.query(User).count() == 0


def test_the_delete_command_removes_one_account_after_a_yes(client, waiting, db, monkeypatch, capsys):  # noqa: F811
    FakeClaude(fenced(GOOD_CODE), REVIEW).install(monkeypatch)
    sign_up(client, "go@example.com")
    run_id = client.post("/runs", json=REQUEST).json()["id"]
    monkeypatch.setattr("builtins.input", lambda question: pytest.fail("should not ask"))
    assert users.main(["delete", "go@example.com"]) == 1  # still running
    assert users.main(["delete", "nobody@example.com"]) == 1
    worker.do_run(run_id)

    monkeypatch.setattr("builtins.input", lambda question: "")
    assert users.main(["delete", "go@example.com"]) == 0
    assert "go@example.com  signed up" in capsys.readouterr().out
    assert db.query(User).count() == 2

    monkeypatch.setattr("builtins.input", lambda question: "y")
    assert users.main(["delete", "GO@example.com"]) == 0
    db.expire_all()
    assert [u.email for u in db.query(User)] == ["a@example.com"]
    assert db.query(Run).count() == 0
