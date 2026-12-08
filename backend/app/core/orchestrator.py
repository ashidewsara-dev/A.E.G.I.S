"""Select Claude or local Qwen and expose a token-streaming interface."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any, AsyncIterator

from app.core.config import settings
from app.services.local_ai import generate_local_response, generate_local_response_stream
from app.services.online_ai import (
    ClaudeAPIError,
    ClaudeConfigurationError,
    generate_online_response,
    generate_online_response_stream,
)


# Time until which Hybrid mode skips Claude after a failure.
_claude_retry_at = 0.0

NOT_CONFIGURED_HELP = (
    "You can add ANTHROPIC_API_KEY to the project-root .env file, or switch to Local mode."
)


async def _local_result(
    message: str,
    mode: str,
    history: list[dict[str, Any]] | None,
    *,
    fallback_reason: str | None = None,
    context: str | None = None,
) -> dict[str, Any]:
    answer = await generate_local_response(message=message, history=history, context=context)
    result: dict[str, Any] = {
        "assistant_response": answer,
        "provider": "ollama_fallback" if fallback_reason else "ollama",
        "model": settings.ollama_model,
        "mode": mode,
        "sent_online": False,
    }
    if fallback_reason:
        result["fallback_reason"] = fallback_reason
    return result


async def generate_response(
    message: str,
    mode: str = "hybrid",
    history: list[dict[str, Any]] | None = None,
    context: str | None = None,
) -> dict[str, Any]:
    """Complete-response interface (the dashboard uses the streaming one)."""
    normalized_mode = mode.lower().strip()
    if normalized_mode == "local":
        try:
            return await _local_result(message, normalized_mode, history, context=context)
        except RuntimeError as error:
            return {"assistant_response": f"Local AI is unavailable. {error}", "provider": "ollama_error", "model": settings.ollama_model, "mode": normalized_mode, "sent_online": False}
    if normalized_mode not in ("online", "hybrid"):
        return {"assistant_response": "Unsupported AI mode. Choose Local, Online, or Hybrid.", "provider": "configuration_error", "mode": normalized_mode, "sent_online": False}
    claude_error: str | None = None
    if settings.anthropic_api_key:
        try:
            answer = await generate_online_response(message, history, context=context)
            return {"assistant_response": answer, "provider": "claude", "model": settings.anthropic_model, "mode": normalized_mode, "sent_online": True}
        except (ClaudeAPIError, ClaudeConfigurationError) as error:
            claude_error = str(error)
    else:
        claude_error = "Claude API key is not configured."
    if normalized_mode == "online":
        return {"assistant_response": f"Claude is not available. {claude_error} {NOT_CONFIGURED_HELP}", "provider": "claude_error" if settings.anthropic_api_key else "claude_not_configured", "model": settings.anthropic_model, "mode": normalized_mode, "sent_online": False}
    try:
        return await _local_result(message, normalized_mode, history, fallback_reason=claude_error, context=context)
    except RuntimeError as local_error:
        return {"assistant_response": f"Neither Claude nor the local AI engine is available. Claude: {claude_error} Local AI: {local_error}", "provider": "hybrid_error", "mode": normalized_mode, "sent_online": False}


# Questions that usually need up-to-date information.
WEB_WORDS = re.compile(
    r"\b(search the web|look up|latest|news|today'?s|tonight|currently|right now|"
    r"this (?:week|month|year)|weather|price of|exchange rate|who won|score)\b",
    re.I,
)
SEARCH_TIMEOUT_SECONDS = 20.0


async def stream_response(
    message: str,
    mode: str = "hybrid",
    history: list[dict[str, Any]] | None = None,
    web: bool = False,
    context: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Answer with Claude web search when the question needs it, otherwise normally."""
    searching = (
        web
        and mode in ("online", "hybrid")
        and bool(settings.anthropic_api_key)
        and bool(WEB_WORDS.search(message))
    )
    if searching:
        found: dict[str, Any] = {}
        iterator = generate_online_response_stream(message, history, found=found, context=context).__aiter__()
        try:
            first = await asyncio.wait_for(anext(iterator), SEARCH_TIMEOUT_SECONDS)
        except (TimeoutError, ClaudeAPIError, ClaudeConfigurationError, StopAsyncIteration) as error:
            print(f"Web search failed: {error!r}")
            yield {"type": "token", "text": "I could not search the web, so this may be out of date. "}
        else:
            yield {"type": "meta", "provider": "claude_search", "model": settings.anthropic_model, "mode": mode, "sent_online": True}
            yield {"type": "token", "text": first}
            try:
                async for chunk in iterator:
                    yield {"type": "token", "text": chunk}
            except ClaudeAPIError as error:
                yield {"type": "error", "message": f"Claude stream interrupted: {error}"}
                return
            sources = [{"url": url, "title": title} for url, title in found.get("sources", {}).items()]
            yield {"type": "sources", "sources": sources[:5], "suggestions": ""}
            yield {"type": "done"}
            return

    async for item in _stream_answer(message, mode, history, context):
        yield item


async def _stream_answer(
    message: str,
    mode: str = "hybrid",
    history: list[dict[str, Any]] | None = None,
    context: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Yield metadata, text chunks and completion/error events.

    Hybrid mode falls back to Qwen if Claude fails before producing any text.
    Once Claude has emitted text, a later stream failure is reported rather
    than silently switching models mid-answer.
    """
    normalized_mode = mode.lower().strip()
    if normalized_mode not in ("local", "online", "hybrid"):
        yield {"type": "error", "message": "Unsupported AI mode. Choose Local, Online, or Hybrid."}
        return

    if normalized_mode == "local":
        yield {"type": "meta", "provider": "ollama", "model": settings.ollama_model, "mode": normalized_mode, "sent_online": False}
        try:
            async for chunk in generate_local_response_stream(message, history, context):
                yield {"type": "token", "text": chunk}
            yield {"type": "done"}
        except RuntimeError as error:
            yield {"type": "error", "message": f"Local AI is unavailable. {error}"}
        return

    global _claude_retry_at
    claude_error: str | None = None
    hybrid = normalized_mode == "hybrid"
    if hybrid and time.monotonic() < _claude_retry_at:
        claude_error = "Claude failed recently, so the local model is being used."
    elif settings.anthropic_api_key:
        iterator = generate_online_response_stream(message, history, context=context).__aiter__()
        limit = settings.claude_first_token_timeout if hybrid else None
        failed = True
        try:
            first_chunk = await asyncio.wait_for(anext(iterator), limit)
            failed = False
        except TimeoutError:
            claude_error = f"Claude sent nothing within {limit:g} seconds."
        except (ClaudeAPIError, ClaudeConfigurationError, StopAsyncIteration) as error:
            claude_error = str(error) or "Claude completed without a text response."
        if failed and hybrid:
            _claude_retry_at = time.monotonic() + settings.claude_cooldown_seconds
            print(f"Switching to the local model: {claude_error}")
        if not failed:
            yield {"type": "meta", "provider": "claude", "model": settings.anthropic_model, "mode": normalized_mode, "sent_online": True}
            yield {"type": "token", "text": first_chunk}
            try:
                async for chunk in iterator:
                    yield {"type": "token", "text": chunk}
                yield {"type": "done"}
            except ClaudeAPIError as error:
                yield {"type": "error", "message": f"Claude stream interrupted: {error}"}
            return
    else:
        claude_error = "Claude API key is not configured."

    if normalized_mode == "online":
        yield {"type": "meta", "provider": "claude_error" if settings.anthropic_api_key else "claude_not_configured", "model": settings.anthropic_model, "mode": normalized_mode, "sent_online": False}
        yield {"type": "error", "message": f"Claude is not available. {claude_error} {NOT_CONFIGURED_HELP}"}
        return

    yield {"type": "meta", "provider": "ollama_fallback", "model": settings.ollama_model, "mode": normalized_mode, "fallback_reason": claude_error, "sent_online": False}
    try:
        async for chunk in generate_local_response_stream(message, history, context):
            yield {"type": "token", "text": chunk}
        yield {"type": "done"}
    except RuntimeError as error:
        yield {"type": "error", "message": f"Neither Claude nor the local AI engine is available. Claude: {claude_error} Local AI: {error}"}
