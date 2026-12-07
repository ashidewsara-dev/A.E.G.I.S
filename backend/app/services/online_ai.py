"""Gemini cloud AI provider using Google's Interactions API."""

from __future__ import annotations

import json
from typing import Any, AsyncIterator

import httpx

from app.core.config import settings
from app.core.context import context_text
from app.services.http import get_client


SYSTEM_INSTRUCTION = """You are A.E.G.I.S. (Artificially Enhanced Guidance and Intelligent Support),
a helpful personal AI assistant. Be accurate, friendly, and clear. Give direct
answers first, then useful detail. When you are unsure, say so. Do not claim to
have performed actions on the user's computer unless an approved A.E.G.I.S. tool
has actually executed and confirmed the action. Never ask the user to reveal API
keys, passwords, or other secrets in chat. Your answers are spoken aloud: start
with a short sentence, use plain text without Markdown, and keep it to a few
sentences unless the user asks for detail.
""".strip()


def _thinking_level() -> str:
    if settings.gemini_thinking_level:
        return settings.gemini_thinking_level
    return "minimal" if "flash-lite" in settings.gemini_model else "low"


class GeminiConfigurationError(RuntimeError):
    """Raised when Gemini has not been configured."""


class GeminiAPIError(RuntimeError):
    """Raised when the Gemini API request fails or returns no text."""


def _build_interaction_history(
    history: list[dict[str, Any]] | None,
    current_message: str,
) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for item in (history or [])[-settings.chat_history_messages :]:
        role = item.get("role")
        content = str(item.get("content", "")).strip()
        if role not in ("user", "assistant") or not content:
            continue
        content = content[-settings.chat_history_chars_per_message :]
        steps.append({
            "type": "user_input" if role == "user" else "model_output",
            "content": [{"type": "text", "text": content}],
        })
    steps.append({
        "type": "user_input",
        "content": [{"type": "text", "text": current_message.strip()}],
    })
    return steps


def _extract_output_text(payload: dict[str, Any]) -> str:
    """Extract text from the non-streaming Interactions API response shape."""
    direct_text = payload.get("output_text")
    if isinstance(direct_text, str) and direct_text.strip():
        return direct_text.strip()

    chunks: list[str] = []
    steps = payload.get("steps", [])
    if isinstance(steps, list):
        for step in reversed(steps):
            if not isinstance(step, dict) or step.get("type") != "model_output":
                continue
            content = step.get("content", [])
            if not isinstance(content, list):
                continue
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    text = part.get("text")
                    if isinstance(text, str):
                        chunks.append(text)
            if chunks:
                break
    return "".join(chunks).strip()


def _collect_sources(node: Any, found: dict[str, Any]) -> None:
    """Gather citations and Google's search suggestions from a stream event."""
    if isinstance(node, dict):
        if node.get("type") == "url_citation" and str(node.get("url", "")).startswith("https://"):
            found.setdefault("sources", {})[node["url"]] = str(node.get("title") or "source")
        if isinstance(node.get("search_suggestions"), str):
            found["suggestions"] = node["search_suggestions"]
        for value in node.values():
            _collect_sources(value, found)
    elif isinstance(node, list):
        for value in node:
            _collect_sources(value, found)


def _error_detail(status: int) -> str:
    if status in (401, 403):
        return "Gemini rejected the API key or the project is not allowed to use this model."
    if status == 429:
        return "Gemini rate limit or quota reached. Check Google AI Studio usage and limits."
    if status == 404:
        return f"Gemini model or API endpoint was not found. Check GEMINI_MODEL ({settings.gemini_model})."
    return f"Gemini returned HTTP {status}. Check the backend logs and API configuration."


async def generate_online_response_stream(
    message: str,
    history: list[dict[str, Any]] | None = None,
    found: dict[str, Any] | None = None,
) -> AsyncIterator[str]:
    """Yield text deltas. Passing a "found" dict turns on Google Search."""
    if not settings.gemini_api_key:
        raise GeminiConfigurationError(
            "Gemini is not configured. Add GEMINI_API_KEY to the project-root .env file."
        )

    payload = {
        "model": settings.gemini_model,
        "input": _build_interaction_history(history, message),
        "system_instruction": SYSTEM_INSTRUCTION + context_text(),
        "generation_config": {
            "thinking_level": _thinking_level(),
            "max_output_tokens": settings.gemini_max_output_tokens,
        },
        "store": False,
        "stream": True,
    }
    if found is not None:
        payload["tools"] = [{"type": "google_search"}]
    timeout = httpx.Timeout(settings.gemini_timeout_seconds, connect=15.0)
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "x-goog-api-key": settings.gemini_api_key,
    }
    received_text = False

    try:
        async with get_client().stream(
            "POST", settings.gemini_api_url, headers=headers, json=payload,
            timeout=timeout,
        ) as response:
            if response.is_error:
                raise GeminiAPIError(_error_detail(response.status_code))

            data_lines: list[str] = []
            async for line in response.aiter_lines():
                if not line:
                    if not data_lines:
                        continue
                    raw_data = "\n".join(data_lines)
                    data_lines.clear()
                    try:
                        event = json.loads(raw_data)
                    except json.JSONDecodeError:
                        continue

                    if found is not None:
                        _collect_sources(event, found)

                    if event.get("event_type") == "error":
                        error = event.get("error", {})
                        raise GeminiAPIError(
                            str(error.get("message") or "Gemini streaming request failed.")
                        )

                    if event.get("event_type") == "step.delta":
                        delta = event.get("delta", {})
                        if isinstance(delta, dict) and delta.get("type") == "text":
                            chunk = delta.get("text")
                            if isinstance(chunk, str) and chunk:
                                received_text = True
                                yield chunk
                    continue

                if line.startswith("data:"):
                    data_lines.append(line[5:].strip())

            # Process a final SSE data frame even if the stream omitted its blank line.
            if data_lines:
                try:
                    event = json.loads("\n".join(data_lines))
                    delta = event.get("delta", {})
                    if event.get("event_type") == "step.delta" and delta.get("type") == "text":
                        chunk = delta.get("text")
                        if isinstance(chunk, str) and chunk:
                            received_text = True
                            yield chunk
                except (json.JSONDecodeError, AttributeError):
                    pass

    except httpx.TimeoutException as exc:
        raise GeminiAPIError("Gemini did not respond before the timeout. Please try again.") from exc
    except httpx.ConnectError as exc:
        raise GeminiAPIError("Could not reach the Gemini API. Check your internet connection.") from exc
    except httpx.RequestError as exc:
        raise GeminiAPIError("A network error occurred while contacting Gemini.") from exc

    if not received_text:
        raise GeminiAPIError("Gemini completed without a text response.")


# Keep the existing non-streaming interface available for other backend callers.
async def generate_online_response(
    message: str,
    history: list[dict[str, Any]] | None = None,
) -> str:
    chunks: list[str] = []
    async for chunk in generate_online_response_stream(message, history):
        chunks.append(chunk)
    answer = "".join(chunks).strip()
    if not answer:
        raise GeminiAPIError("Gemini completed without a text response.")
    return answer
