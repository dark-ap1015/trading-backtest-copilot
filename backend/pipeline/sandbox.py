"""Step 3: runs signal code in an E2B sandbox with no internet, no keys and only the bars it needs."""

import io
import json
import logging
from importlib.metadata import version
from pathlib import Path
from typing import Protocol, Self

import e2b
import httpx
import pandas as pd

from backend.pipeline import PipelineError, require_key
from backend.settings import settings

logger = logging.getLogger("uvicorn.error")

HARNESS = (Path(__file__).parent / "harness.py").read_text()
FOLDER = "/home/user/work"
RUN_SECONDS = 120
SANDBOX_SECONDS = 1800  # E2B shuts it down after this even if our server crashes
MAX_OUTPUT_BYTES = 40_000_000


class CodeError(Exception):
    """The strategy code failed. The text can go back to Claude to be fixed."""


class Box(Protocol):
    """A place to run one piece of signal code. Tests use a local one."""

    def __enter__(self) -> Self: ...
    def __exit__(self, *exc) -> None: ...
    def add_bars(self, bars: pd.DataFrame) -> None: ...
    def run(self) -> pd.DataFrame: ...


def read_signals(raw: bytes) -> pd.DataFrame:
    """The sandbox's output is untrusted, so it is plain text and read as such."""
    if len(raw) > MAX_OUTPUT_BYTES:
        raise CodeError("The code returned far too many signals")
    try:
        return pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False)
    except (ValueError, UnicodeDecodeError):
        raise CodeError("The signals could not be read as a table") from None


class E2BBox:
    def __init__(self, code: str, params: dict):
        self._files = {"harness.py": HARNESS, "strategy.py": code, "params.json": json.dumps(params)}
        self._parts = 0

    def __enter__(self) -> Self:
        require_key("E2B_API_KEY")
        try:
            self._sandbox = e2b.Sandbox.create(
                template=settings.e2b_template, timeout=SANDBOX_SECONDS, allow_internet_access=False
            )
        except (e2b.SandboxException, e2b.AuthenticationException, httpx.HTTPError):
            logger.exception("Could not start a sandbox. Has it been built? python -m backend.pipeline build-sandbox")
            raise PipelineError("We couldn't start the test sandbox. This is a problem on our side.") from None
        try:
            for name, text in self._files.items():
                self._sandbox.files.write(f"{FOLDER}/{name}", text)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *exc) -> None:
        try:
            self._sandbox.kill()
        except Exception:  # it also ends by itself
            logger.warning("Could not stop a sandbox")

    def add_bars(self, bars: pd.DataFrame) -> None:
        self._sandbox.files.write(f"{FOLDER}/bars_{self._parts:03}.parquet", bars.to_parquet(index=False))
        self._parts += 1

    def run(self) -> pd.DataFrame:
        try:
            self._sandbox.commands.run("rm -f signals.csv; python harness.py", cwd=FOLDER, timeout=RUN_SECONDS)
        except e2b.CommandExitException as e:
            raise CodeError((e.stderr or "The code stopped without an error message")[-3000:]) from None
        except e2b.TimeoutException:
            raise CodeError(f"The code took longer than {RUN_SECONDS} seconds") from None
        raw = b""
        try:
            for chunk in self._sandbox.files.read(f"{FOLDER}/signals.csv", format="stream"):
                raw += chunk
                if len(raw) > MAX_OUTPUT_BYTES:
                    break
        except (e2b.NotFoundException, e2b.FileNotFoundException):
            raise CodeError("The code stopped before returning any signals") from None
        return read_signals(raw)


def build_template() -> None:
    """Prepare the sandbox image once, with the same package versions we test with."""
    require_key("E2B_API_KEY")
    packages = [f"{name}=={version(name)}" for name in ("numpy", "pandas", "pyarrow")]
    template = e2b.Template().from_python_image("3.13").pip_install(packages)
    e2b.Template.build(
        template, settings.e2b_template, cpu_count=2, memory_mb=2048, on_build_logs=lambda entry: print(entry.message)
    )
