from collections.abc import AsyncIterator
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import _interactions_errors as ie
from google.genai import interactions

load_dotenv()

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
_client: genai.Client | None = None


class GeminiServiceError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def get_client() -> genai.Client:
    global _client
    if _client is not None:
        return _client

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise GeminiServiceError(500, "GEMINI_API_KEY is not set in .env")

    _client = genai.Client(api_key=api_key)
    return _client


def _translate_error(exc: ie.APIError) -> GeminiServiceError:
    if isinstance(exc, ie.APITimeoutError):
        return GeminiServiceError(504, "Upstream Gemini request timed out")
    if isinstance(exc, ie.APIConnectionError):
        return GeminiServiceError(503, "Unable to reach Gemini API")
    if isinstance(exc, ie.APIStatusError):
        code = exc.status_code if exc.status_code in {400, 401, 403, 429} else 502
        return GeminiServiceError(code, exc.message)
    return GeminiServiceError(502, exc.message)


def _extract_usage(usage: interactions.Usage | None) -> dict[str, int | None] | None:
    if usage is None:
        return None
    return {
        "input_tokens": usage.total_input_tokens,
        "output_tokens": usage.total_output_tokens,
        "total_tokens": usage.total_tokens,
    }


def _build_params(
    prompt: str,
    previous_interaction_id: str | None,
    model: str,
) -> dict[str, object]:
    params: dict[str, object] = {"model": model, "input": prompt}
    if previous_interaction_id:
        params["previous_interaction_id"] = previous_interaction_id
    return params


async def send_prompt(
    prompt: str,
    previous_interaction_id: str | None = None,
    model: str = DEFAULT_MODEL,
) -> dict[str, object]:
    client = get_client()
    params = _build_params(prompt, previous_interaction_id, model)

    start = time.perf_counter()
    try:
        interaction = await client.aio.interactions.create(**params)
    except ie.APIError as exc:
        raise _translate_error(exc) from exc
    latency_ms = round((time.perf_counter() - start) * 1000, 2)

    return {
        "reply": interaction.output_text or "",
        "interaction_id": interaction.id,
        "model": interaction.model or model,
        "latency_ms": latency_ms,
        "usage": _extract_usage(interaction.usage),
    }


async def stream_prompt(
    prompt: str,
    previous_interaction_id: str | None = None,
    model: str = DEFAULT_MODEL,
) -> AsyncIterator[dict[str, object]]:
    client = get_client()
    params = _build_params(prompt, previous_interaction_id, model)

    start = time.perf_counter()
    try:
        stream = await client.aio.interactions.create(**params, stream=True)
        interaction_id = ""
        usage = None

        async for event in stream:
            if event.event_type == "step.delta" and event.delta.type == "text":
                yield {"type": "delta", "text": event.delta.text}
            elif event.event_type == "interaction.completed":
                interaction_id = event.interaction.id
                usage = _extract_usage(event.interaction.usage)
            elif event.event_type == "error":
                message = event.error.message if event.error else "Gemini stream error"
                yield {"type": "error", "message": message}
                return
    except ie.APIError as exc:
        raise _translate_error(exc) from exc

    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    yield {
        "type": "done",
        "interaction_id": interaction_id,
        "model": model,
        "latency_ms": latency_ms,
        "usage": usage,
    }
