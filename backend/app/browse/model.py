# backend/app/browse/model.py
"""The Gemini Computer Use call: one `decide` step per turn with a timeout and readable errors."""

import asyncio
import os

from google import genai
from google.genai import errors, types

from app.browse.agent import SYSTEM, Decide

MODEL = "gemini-2.5-computer-use-preview-10-2025"
STEP_TIMEOUT_S = 60
RETRY_CODES = (429, 500, 503)
RETRY_DELAYS_S = (2, 5, 10)  # a busy model usually recovers within seconds


class BrowseModelError(RuntimeError):
    """A failure whose message is safe to show to the user."""


def make_decide(model: str | None = None) -> Decide:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise BrowseModelError("GEMINI_API_KEY is not set")
    client = genai.Client(api_key=key)
    name = model or os.getenv("FRIDAY_BROWSE_MODEL") or MODEL
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM,
        tools=[types.Tool(computer_use=types.ComputerUse(environment=types.Environment.ENVIRONMENT_BROWSER))],
        thinking_config=types.ThinkingConfig(include_thoughts=True),
    )

    async def decide(contents: list[types.Content]) -> types.Content | None:
        for delay in (*RETRY_DELAYS_S, None):
            try:
                resp = await asyncio.wait_for(
                    client.aio.models.generate_content(model=name, contents=contents, config=config), STEP_TIMEOUT_S
                )
                return resp.candidates[0].content if resp.candidates else None
            except TimeoutError as e:
                raise BrowseModelError(f"the browser model did not answer within {STEP_TIMEOUT_S} s") from e
            except errors.APIError as e:
                if delay is None or getattr(e, "code", None) not in RETRY_CODES:
                    raise BrowseModelError(f"the browser model failed: {type(e).__name__} {getattr(e, 'code', '')}") from e
                await asyncio.sleep(delay)
        return None

    return decide
