"""Step 1: read a plain-English strategy into rules the user can check and edit."""

import json

from pydantic import BaseModel, ConfigDict, Field

from backend.pipeline.llm import Usage, ask_json
from backend.pipeline.prompts import PARSE_SYSTEM
from backend.pipeline.spec import ParsedStrategy
from backend.settings import settings


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(max_length=500)
    answer: str = Field(min_length=1, max_length=500)


def parse_strategy(description: str, answers: list[Answer], usage: Usage) -> ParsedStrategy:
    message = json.dumps({"description": description, "answers": [a.model_dump() for a in answers]})
    return ask_json(settings.model_text, PARSE_SYSTEM, message, ParsedStrategy, usage)
