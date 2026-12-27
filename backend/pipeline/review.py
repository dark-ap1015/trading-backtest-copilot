"""Step 5: Claude explains numbers that are already computed. Any figure we didn't send is refused."""

import json
import logging
import re

from pydantic import BaseModel, ConfigDict

from backend.pipeline import PipelineError
from backend.pipeline.llm import Usage, ask_json
from backend.pipeline.prompts import REVIEW_SYSTEM
from backend.settings import settings

logger = logging.getLogger("uvicorn.error")

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_FORBIDDEN = re.compile(
    r"probabilit|chance of passing|likely to pass|will (?:likely |probably )?(?:pass|fail)|guarantee", re.IGNORECASE
)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: str
    cause: str
    next_test: str


def _numbers(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in _NUMBER.findall(text)}


def problems(review: Review, facts: dict) -> list[str]:
    """What the review says that the facts do not support."""
    known = _numbers(json.dumps(facts))
    found = []
    invented = (_numbers(review.verdict) | _numbers(review.cause)) - known
    # A new test may name a new setting, such as a wider stop, but never a new result.
    results = re.findall(r"\$\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s?(?:%|percent)", review.next_test)
    invented |= set().union(*map(_numbers, results)) - known
    if invented:
        found.append(f"these numbers are not in the data: {', '.join(f'{n:g}' for n in sorted(invented))}")
    if _FORBIDDEN.search(" ".join((review.verdict, review.cause, review.next_test))):
        found.append("it predicts the future or calls the pass rate a probability")
    return found


def write_review(facts: dict, usage: Usage) -> dict | None:
    """The review, or None. A result is complete without one, so a failure here never fails the run."""
    message = json.dumps(facts)
    try:
        for _ in range(2):
            review = ask_json(settings.model_text, REVIEW_SYSTEM, message, Review, usage)
            wrong = problems(review, facts)
            if not wrong:
                return review.model_dump()
            message = f"{json.dumps(facts)}\n\nYour last review was rejected because {' and '.join(wrong)}. Write it again."
        logger.warning("A review was left out: %s", wrong)
    except PipelineError as e:
        logger.warning("A review was left out: %s", e)
    return None
