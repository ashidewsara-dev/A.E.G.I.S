"""Select Gemini or local Qwen and expose a token-streaming interface."""

from __future__ import annotations

import asyncio
import time
from typing import Any, AsyncIterator

from app.core.config import settings
from app.services.local_ai import generate_local_response, generate_local_response_stream
from app.services.online_ai import (
    GeminiAPIError,
    GeminiConfigurationError,
    generate_online_response,
    generate_online_response_stream,
)


# Time until which Hybrid mode skips Gemini after a failure.
_gemini_retry_at = 0.0


async def _local_result(
    message: str,
    mode: str,
    history: list[dict[str, Any]] | None,
    *,
    fallback_reason: str | None = None,
) -> dict[str, Any]:
    answer = await generate_local_response(message=message, history=history)
    result: dict[str, Any] = {
        "assistant_response": answer,
        "provider": "ollama_fallback" if fallback_reason else "ollama",
        "model": settings.ollama_model,
        "mode": mode,
    }
    if fallback_reason:
        result["fallback_reason"] = fallback_reason
    return result


async def generate_response(
    message: str,
    mode: str = "hybrid",
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Existing complete-response interface retained for compatibility."""
    normalized_mode = mode.lower().strip()
    if normalized_mode == "local":
        try:
            return await _local_result(message, normalized_mode, history)
        except RuntimeError as error:
            return {"assistant_response": f"Local AI is unavailable. {error}", "provider": "ollama_error", "model": settings.ollama_model, "mode": normalized_mode}
    if normalized_mode not in ("online", "hybrid"):
        return {"assistant_response": "Unsupported AI mode. Choose Local, Online, or Hybrid.", "provider": "configuration_error", "mode": normalized_mode}
    gemini_error: str | None = None
    if settings.gemini_api_key:
        try:
            answer = await generate_online_response(message, history)
            return {"assistant_response": answer, "provider": "gemini", "model": settings.gemini_model, "mode": normalized_mode}
        except (GeminiAPIError, GeminiConfigurationError) as error:
            gemini_error = str(error)
    else:
        gemini_error = "Gemini API key is not configured."
    if normalized_mode == "online":
        return {"assistant_response": f"Gemini is not available. {gemini_error} You can add GEMINI_API_KEY to the project-root .env file, or switch to Local mode.", "provider": "gemini_error" if settings.gemini_api_key else "gemini_not_configured", "model": settings.gemini_model, "mode": normalized_mode}
    try:
        return await _local_result(message, normalized_mode, history, fallback_reason=gemini_error)
    except RuntimeError as local_error:
        return {"assistant_response": f"Neither Gemini nor the local AI engine is available. Gemini: {gemini_error} Local AI: {local_error}", "provider": "hybrid_error", "mode": normalized_mode}


async def stream_response(
    message: str,
    mode: str = "hybrid",
    history: list[dict[str, Any]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Yield metadata, text chunks and completion/error events.

    Hybrid mode falls back to Qwen if Gemini fails before producing any text.
    Once Gemini has emitted text, a later stream failure is reported rather
    than silently switching models mid-answer.
    """
    normalized_mode = mode.lower().strip()
    if normalized_mode not in ("local", "online", "hybrid"):
        yield {"type": "error", "message": "Unsupported AI mode. Choose Local, Online, or Hybrid."}
        return

    if normalized_mode == "local":
        yield {"type": "meta", "provider": "ollama", "model": settings.ollama_model, "mode": normalized_mode}
        try:
            async for chunk in generate_local_response_stream(message, history):
                yield {"type": "token", "text": chunk}
            yield {"type": "done"}
        except RuntimeError as error:
            yield {"type": "error", "message": f"Local AI is unavailable. {error}"}
        return

    global _gemini_retry_at
    gemini_error: str | None = None
    hybrid = normalized_mode == "hybrid"
    if hybrid and time.monotonic() < _gemini_retry_at:
        gemini_error = "Gemini failed recently, so the local model is being used."
    elif settings.gemini_api_key:
        iterator = generate_online_response_stream(message, history).__aiter__()
        limit = settings.gemini_first_token_timeout if hybrid else None
        failed = True
        try:
            first_chunk = await asyncio.wait_for(anext(iterator), limit)
            failed = False
        except TimeoutError:
            gemini_error = f"Gemini sent nothing within {limit:g} seconds."
        except (GeminiAPIError, GeminiConfigurationError, StopAsyncIteration) as error:
            gemini_error = str(error) or "Gemini completed without a text response."
        if failed and hybrid:
            _gemini_retry_at = time.monotonic() + settings.gemini_cooldown_seconds
            print(f"Switching to the local model: {gemini_error}")
        if not failed:
            yield {"type": "meta", "provider": "gemini", "model": settings.gemini_model, "mode": normalized_mode}
            yield {"type": "token", "text": first_chunk}
            try:
                async for chunk in iterator:
                    yield {"type": "token", "text": chunk}
                yield {"type": "done"}
            except GeminiAPIError as error:
                yield {"type": "error", "message": f"Gemini stream interrupted: {error}"}
            return
    else:
        gemini_error = "Gemini API key is not configured."

    if normalized_mode == "online":
        yield {"type": "meta", "provider": "gemini_error" if settings.gemini_api_key else "gemini_not_configured", "model": settings.gemini_model, "mode": normalized_mode}
        yield {"type": "error", "message": f"Gemini is not available. {gemini_error} You can add GEMINI_API_KEY to the project-root .env file, or switch to Local mode."}
        return

    yield {"type": "meta", "provider": "ollama_fallback", "model": settings.ollama_model, "mode": normalized_mode, "fallback_reason": gemini_error}
    try:
        async for chunk in generate_local_response_stream(message, history):
            yield {"type": "token", "text": chunk}
        yield {"type": "done"}
    except RuntimeError as error:
        yield {"type": "error", "message": f"Neither Gemini nor the local AI engine is available. Gemini: {gemini_error} Local AI: {error}"}
