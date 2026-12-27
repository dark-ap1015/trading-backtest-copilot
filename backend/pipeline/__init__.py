"""Turns a plain-English strategy into a tested result.

parse -> user confirms -> signal code -> sandbox -> look-ahead check -> engine -> review

Claude reads the strategy, writes entry signals and explains finished numbers. It never
calculates a result.
"""


import logging
import os

logger = logging.getLogger("uvicorn.error")


class PipelineError(Exception):
    """Something went wrong. The message is written for the user and safe to show."""


def require_key(name: str) -> None:
    if not os.environ.get(name, "").strip():
        logger.error("Add %s to your .env file, then restart", name)
        raise PipelineError("Testing isn't set up yet. This is a problem on our side.")
