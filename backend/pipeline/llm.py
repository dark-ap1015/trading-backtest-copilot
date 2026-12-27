"""One way to call Claude, with every early stop handled."""

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from backend.pipeline import PipelineError, require_key
from backend.settings import settings

logger = logging.getLogger("uvicorn.error")
Model = TypeVar("Model", bound=BaseModel)

# Thinking counts towards this, so it is far larger than any reply we want.
MAX_TOKENS = 16_000


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@lru_cache
def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic(timeout=300)


def _send(model: str, system: str, user: str, output_config: dict, usage: Usage) -> tuple[str, str]:
    require_key("ANTHROPIC_API_KEY")
    try:
        reply = _client().beta.messages.create(
            model=model,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config=output_config,
            # If a safety check wrongly declines a request, Anthropic retries it on another model.
            betas=["server-side-fallback-2026-07-01"],
            extra_body={"fallbacks": "default"},
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        logger.exception("Anthropic refused the API key")
        raise PipelineError("The AI service rejected our key. This is a problem on our side.") from None
    except anthropic.RateLimitError:
        raise PipelineError("The AI service is busy. Wait a minute and try again.") from None
    except anthropic.APIConnectionError:
        raise PipelineError("We couldn't reach the AI service. Try again in a minute.") from None
    except anthropic.APIError:
        logger.exception("Anthropic request failed")
        raise PipelineError("The AI service returned an error. Try again in a minute.") from None

    used = reply.usage
    cached = (used.cache_read_input_tokens or 0) + (used.cache_creation_input_tokens or 0)
    usage.input_tokens += used.input_tokens + cached
    usage.output_tokens += used.output_tokens

    if reply.stop_reason == "refusal":
        raise PipelineError("The AI service declined this request. Describe only the trading rules and try again.")
    if reply.stop_reason == "max_tokens":
        raise PipelineError("This strategy was too long to process. Shorten it and try again.")
    texts = [block.text for block in reply.content if block.type == "text"]
    return str(reply.stop_reason), texts[-1] if texts else ""


def ask_text(model: str, system: str, user: str, usage: Usage) -> str:
    _, text = _send(model, system, user, {"effort": settings.model_effort}, usage)
    if not text.strip():
        raise PipelineError("The AI service sent an empty reply. Try again.")
    return text


def ask_json(model: str, system: str, user: str, schema: type[Model], usage: Usage) -> Model:
    """A reply that fits `schema`. A reply that breaks its rules is sent back once to be corrected."""
    output_config = {
        "effort": settings.model_effort,
        "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)},
    }
    message = user
    for _ in range(2):
        stop_reason, text = _send(model, system, message, output_config, usage)
        if stop_reason != "end_turn":  # such as schema_enforcement_failed: discard it and ask again
            continue
        try:
            return schema.model_validate_json(text)
        except ValidationError as e:
            problems = "; ".join(f"{'.'.join(map(str, p['loc']))}: {p['msg']}" for p in e.errors()[:10])
            message = f"{user}\n\nYour last reply was rejected: {problems}\nReply again with these fixed."
    raise PipelineError("The AI service couldn't turn this into clear rules. Reword it and try again.")
