import asyncio
import json
import logging

import openai
from pydantic import ValidationError

from app.config import get_settings
from app.schemas import Step

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are a planning engine for an order-processing agent.

Available tools (these are the ONLY tools you may use):

1. cancel_order
   params: {"order_id": "<string>"}
   Cancels the given order.

2. send_email
   params: {"email": "<string>", "message": "<string>"}
   Sends an email with the given message body.

Rules:
- Decompose the user request into a list of steps.
- Each step has: id (e.g. "step_1"), tool, params, depends_on.
- depends_on is a list of step IDs that must complete before this step runs.
- When both cancel_order and send_email appear, send_email MUST depend on the \
cancel_order step.
- Return ONLY a JSON object with a single key "steps" whose value is the array. \
No markdown, no explanation.

Example output:
{"steps": [{"id": "step_1", "tool": "cancel_order", "params": {"order_id": "9921"}, "depends_on": []}, {"id": "step_2", "tool": "send_email", "params": {"email": "user@example.com", "message": "Your order #9921 has been cancelled."}, "depends_on": ["step_1"]}]}
"""


class PlanningError(Exception):
    """Raised when the planner fails to produce a valid execution plan."""


_client: openai.AsyncOpenAI | None = None


def _get_client() -> openai.AsyncOpenAI:
    global _client
    if _client is None:
        _client = openai.AsyncOpenAI(api_key=get_settings().OPENAI_API_KEY)
    return _client


async def plan(user_request: str, *, _retry: int = 0) -> list[Step]:
    """Call the LLM to turn a natural-language request into a DAG of Steps."""
    client = _get_client()
    max_retries = 1

    try:
        logger.info("Calling LLM planner (attempt %d)…", _retry + 1)
        response = await client.chat.completions.create(
            model=get_settings().OPENAI_MODEL,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_request},
            ],
            temperature=0,
        )

        raw = response.choices[0].message.content or ""
        logger.debug("LLM raw output: %s", raw)

        data = json.loads(raw)
        steps_data = data.get("steps", data)
        if not isinstance(steps_data, list):
            raise ValueError("Expected a JSON array of steps")

        steps = [Step.model_validate(s) for s in steps_data]
        logger.info("Planner produced %d step(s)", len(steps))
        return steps

    except (openai.APIError, openai.APITimeoutError) as exc:
        if _retry < max_retries:
            wait = 2 ** (_retry + 1)
            logger.warning("OpenAI transient error (%s), retrying in %ds…", exc, wait)
            await asyncio.sleep(wait)
            return await plan(user_request, _retry=_retry + 1)
        raise PlanningError(f"OpenAI API error after retries: {exc}") from exc

    except (json.JSONDecodeError, ValidationError, ValueError, KeyError) as exc:
        if _retry < max_retries:
            logger.warning("Bad LLM output (%s), retrying…", exc)
            await asyncio.sleep(1)
            return await plan(user_request, _retry=_retry + 1)
        raise PlanningError(f"Failed to parse LLM output: {exc}") from exc
