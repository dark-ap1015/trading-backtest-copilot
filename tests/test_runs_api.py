import pytest

from backend.engine import profiles
from backend.models import Run, StrategyDraft
from backend.pipeline import worker
from backend.pipeline.run import execute
from backend.settings import settings
from tests.pipeline_helpers import GOOD_CODE, READY, REVIEW, SPEC, FakeClaude, LocalBox, fenced
from tests.test_pipeline import prices  # noqa: F401  (a fixture)

REQUEST = {"description": "Opening range", "spec": SPEC, "confirmed": True, "preset_id": "topstep-50k", "commission_dollars": 2.5}


def sign_up(client, email="a@example.com"):
    client.post("/auth/logout")
    assert client.post("/auth/signup", json={"email": email, "password": "long enough password"}).status_code == 200


@pytest.fixture
def waiting(client, prices, monkeypatch):  # noqa: F811
    """A signed-in client whose runs stay queued until the test runs them."""
    started = []
    monkeypatch.setattr(worker, "start", started.append)
    monkeypatch.setattr(worker, "execute", lambda job, progress: execute(job, progress, LocalBox))
    sign_up(client)
    return started


def test_signing_in_is_required(client):
    for method, path in [("get", "/setup"), ("get", "/runs"), ("get", "/runs/1"), ("post", "/runs"), ("post", "/runs/1/final-check"), ("post", "/strategies/parse")]:
        assert getattr(client, method)(path).status_code == 401, path


def test_parse_saves_a_draft_and_counts_it(client, waiting, db, monkeypatch):
    monkeypatch.setattr(settings, "drafts_per_day", 1)
    FakeClaude(READY).install(monkeypatch)
    reply = client.post("/strategies/parse", json={"description": "Opening range"})
    assert reply.json()["status"] == "ready"
    draft = db.query(StrategyDraft).one()
    assert (draft.input_tokens, draft.result["status"]) == (100, "ready")
    assert client.post("/strategies/parse", json={"description": "Again"}).status_code == 429


def test_a_failed_reading_still_records_its_cost(client, waiting, db, monkeypatch):
    FakeClaude(("refusal", "")).install(monkeypatch)
    reply = client.post("/strategies/parse", json={"description": "x"})
    assert (reply.status_code, "declined" in reply.json()["detail"]) == (502, True)
    assert db.query(StrategyDraft).one().input_tokens == 100


def test_a_run_from_start_to_final_check(client, waiting, monkeypatch):
    FakeClaude(fenced(GOOD_CODE), REVIEW, REVIEW).install(monkeypatch)
    created = client.post("/runs", json=REQUEST)
    assert created.status_code == 202, created.text
    run_id = created.json()["id"]
    assert waiting == [run_id]
    assert client.get(f"/runs/{run_id}").json()["status"] == "queued"
    assert client.post(f"/runs/{run_id}/final-check").status_code == 409

    worker.do_run(run_id)
    run = client.get(f"/runs/{run_id}").json()
    assert (run["status"], run["error"], run["synthetic_prices"]) == ("done", None, True)
    assert run["review"] == REVIEW
    assert run["profile"]["id"] == "topstep-50k"
    assert run["engine_version"] and run["data_version"] and "generate_signals" in run["code"]
    assert client.get("/runs").json()[0]["verdict"] == run["result"]["verdict"]

    final_id = client.post(f"/runs/{run_id}/final-check").json()["id"]
    worker.do_run(final_id)
    final = client.get(f"/runs/{final_id}").json()
    assert (final["status"], final["kind"], final["parent_id"]) == ("done", "final_check", run_id)
    assert final["period"]["tested_from"] == run["period"]["unseen_from"]
    assert client.post(f"/runs/{run_id}/final-check").status_code == 409


def test_users_cannot_see_each_others_runs(client, waiting):
    run_id = client.post("/runs", json=REQUEST).json()["id"]
    sign_up(client, "b@example.com")
    assert client.get(f"/runs/{run_id}").status_code == 404
    assert client.post(f"/runs/{run_id}/final-check").status_code == 404
    assert client.get("/runs").json() == []


def test_limits(client, waiting, db, monkeypatch):
    monkeypatch.setattr(settings, "runs_per_day", 1)
    run_id = client.post("/runs", json=REQUEST).json()["id"]
    assert client.post("/runs", json=REQUEST).status_code == 409  # one at a time
    db.query(Run).update({"status": "failed"})
    db.commit()
    assert client.get("/setup").json()["runs_left_today"] == 1  # it never used any AI
    db.query(Run).filter(Run.id == run_id).update({"output_tokens": 50})
    db.commit()
    assert client.get("/setup").json()["runs_left_today"] == 0
    assert client.post("/runs", json=REQUEST).status_code == 429


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"confirmed": False}, "confirm the rules"), ({"preset_id": None}, "either a preset or custom"),
        ({"preset_id": "nope"}, "isn't available"), ({"spec": SPEC | {"contracts": 6}}, "limit of 5"),
        ({"spec": SPEC | {"symbol": "NQ"}}, "no synthetic data"),
    ],
)  # fmt: skip
def test_bad_requests_are_explained_and_cost_nothing(client, waiting, change, message):
    reply = client.post("/runs", json=REQUEST | change)
    assert reply.status_code == 422
    assert message in reply.json()["detail"]
    assert waiting == []


def test_edited_rules_are_not_shown_as_a_firms_own(client, waiting):
    preset = next(p for p in client.get("/setup").json()["presets"] if p["id"] == "topstep-50k")
    custom = preset | {"max_drawdown": 2500, "verified_on": "2026-01-01"}
    run_id = client.post("/runs", json=REQUEST | {"preset_id": None, "custom_profile": custom}).json()["id"]
    profile = client.get(f"/runs/{run_id}").json()["profile"]
    assert (profile["id"], profile["firm"], profile["verified_on"], profile["max_drawdown"]) == ("custom", "Custom", None, 2500)


def test_production_hides_unverified_presets(client, waiting, monkeypatch):
    unverified = {id: p.model_copy(update={"verified_on": None}) for id, p in profiles.all_presets().items()}
    monkeypatch.setattr(profiles, "all_presets", lambda: unverified)
    monkeypatch.setattr(settings, "environment", "production")
    assert client.get("/setup").json()["presets"] == []
    assert client.post("/runs", json=REQUEST).status_code == 422


def test_failures_are_saved_without_leaking_details(client, waiting, monkeypatch):
    run_id = client.post("/runs", json=REQUEST).json()["id"]

    def explode(job, progress):
        raise RuntimeError("password=hunter2")

    monkeypatch.setattr(worker, "execute", explode)
    worker.do_run(run_id)
    run = client.get(f"/runs/{run_id}").json()
    assert (run["status"], run["error"]) == ("failed", "Something went wrong on our side. Try again.")


def test_a_restart_fails_interrupted_runs(client, waiting):
    run_id = client.post("/runs", json=REQUEST).json()["id"]
    worker.fail_interrupted_runs()
    run = client.get(f"/runs/{run_id}").json()
    assert run["status"] == "failed"
    assert "restarted" in run["error"]


def _finished(client, monkeypatch, *replies):
    FakeClaude(*(replies or (fenced(GOOD_CODE), REVIEW))).install(monkeypatch)
    run_id = client.post("/runs", json=REQUEST).json()["id"]
    worker.do_run(run_id)
    return client.get(f"/runs/{run_id}").json()


def test_a_copied_test_reuses_the_code_only_when_entry_rules_are_unchanged(client, waiting, monkeypatch):
    first = _finished(client, monkeypatch)
    # Only a review is scripted, so asking for new signal code would fail the run.
    FakeClaude(REVIEW).install(monkeypatch)
    smaller = REQUEST | {"spec": SPEC | {"contracts": 1}, "based_on": first["id"]}
    second_id = client.post("/runs", json=smaller).json()["id"]
    worker.do_run(second_id)
    second = client.get(f"/runs/{second_id}").json()
    assert (second["status"], second["code"]) == ("done", first["code"])

    changed = REQUEST | {"spec": SPEC | {"stop": "10 points"}, "based_on": first["id"]}
    third_id = client.post("/runs", json=changed).json()["id"]
    assert client.get(f"/runs/{third_id}").json()["code"] is None


def test_a_final_check_suggests_no_changes(client, waiting, monkeypatch):
    first = _finished(client, monkeypatch)
    FakeClaude(REVIEW).install(monkeypatch)
    final_id = client.post(f"/runs/{first['id']}/final-check").json()["id"]
    worker.do_run(final_id)
    assert first["review"]["next_test"]
    assert client.get(f"/runs/{final_id}").json()["review"]["next_test"] is None


def test_the_price_chart_covers_the_trade(client, waiting, monkeypatch):
    run = _finished(client, monkeypatch)
    chart = client.get(f"/runs/{run['id']}/chart", params={"trade": 1}).json()
    times = [bar["time"] for bar in chart["bars"]]
    assert times == sorted(times)
    assert chart["entry_bar"] in times and chart["exit_bar"] in times
    assert client.get(f"/runs/{run['id']}/chart", params={"trade": 0}).status_code == 404
    sign_up(client, "other@example.com")
    assert client.get(f"/runs/{run['id']}/chart", params={"trade": 1}).status_code == 404


def test_the_old_backtester_is_gone_but_its_history_is_readable(client, waiting):
    assert client.post("/backtest", json={}).status_code in (404, 405)
    assert client.post("/correlation", json={}).status_code == 404
    assert client.get("/backtest/history").json() == []
    assert client.get("/backtest/1").status_code == 404


def test_limits_apply_across_all_users(client, waiting, monkeypatch):
    monkeypatch.setattr(settings, "runs_per_day_total", 1)
    assert client.post("/runs", json=REQUEST).status_code == 202
    sign_up(client, "second@example.com")
    assert client.get("/setup").json()["runs_left_today"] == 0
    reply = client.post("/runs", json=REQUEST)
    assert (reply.status_code, "all users" in reply.json()["detail"]) == (429, True)


def test_new_tests_can_be_switched_off(client, waiting, monkeypatch):
    monkeypatch.setattr(settings, "new_tests_enabled", False)
    assert client.post("/strategies/parse", json={"description": "x"}).status_code == 503
    assert client.post("/runs", json=REQUEST).status_code == 503
    assert client.get("/runs").status_code == 200
