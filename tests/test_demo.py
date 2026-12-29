"""The public demo must be made from random prices alone, and no price data may be in git."""

import json
import subprocess
from pathlib import Path

import pytest

from backend import demo
from backend.market_data import store
from backend.pipeline import llm, run, sandbox

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def cut_off(monkeypatch):
    """Fails the test if building the demo touches stored prices, Claude or E2B."""

    def forbidden(*args, **kwargs):
        raise AssertionError("the demo must not use this")

    for target, name in [(run, "load_bars"), (run, "read_manifest"), (store, "load_bars"), (llm, "_client"), (sandbox.E2BBox, "__init__")]:
        monkeypatch.setattr(target, name, forbidden)


@pytest.mark.parametrize("example", demo.EXAMPLES, ids=lambda e: e["slug"])
def test_the_saved_demo_is_exactly_what_random_prices_give(cut_off, example):
    saved = json.loads((demo.FOLDER / f"{example['slug']}.json").read_text())
    assert saved == json.loads(demo.as_text(demo.build(example))), "Run: python -m backend.demo"
    assert saved["run"]["synthetic_prices"] and saved["run"]["result"]["synthetic"]
    assert saved["run"]["data_version"] == "demo" and saved["run"]["review"] is None


def test_there_are_no_other_demo_files():
    assert sorted(p.name for p in demo.FOLDER.iterdir()) == sorted(f"{e['slug']}.json" for e in demo.EXAMPLES)


def test_only_the_demos_own_code_runs_outside_the_sandbox():
    with pytest.raises(ValueError, match="own code"):
        demo._OwnCodeBox("import os", {})


def test_real_bars_cannot_be_passed_in_directly():
    example = demo.EXAMPLES[0]
    job = run.Job(example["spec"], None, None, "databento", code=example["code"])
    with pytest.raises(ValueError, match="must be synthetic"):
        run.execute(job, run.Progress(), synthetic=object())


def test_git_holds_no_price_files_or_secrets():
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True)
    names = [Path(line) for line in files.stdout.splitlines()]
    assert len(names) > 50  # the listing worked
    blocked = {".parquet", ".dbn", ".zst", ".csv", ".dump", ".db"}
    assert [str(p) for p in names if p.suffix in blocked or p.parts[0] == "data" or p.name == ".env"] == []
