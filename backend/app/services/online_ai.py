"""Gemini cloud AI provider using Google's Interactions API.

Conversation history is stored locally in SQLite. Requests use store=false so
A.E.G.I.S. does not create a second persistent copy of chats in Gemini logs.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import settings


SYSTEM_INSTRUCTION = """You are A.E.G.I.S. (Artificially Enhanced Guidance and Intelligent Support),
a helpful personal AI assistant. Be accurate, friendly, and clear. Give direct
answers first, then useful detail. When you are unsure, say so. Do not claim to
have performed actions on the user's computer unless an approved A.E.G.I.S. tool
has actually executed and confirmed the action. Never ask the user to reveal API
keys, passwords, or other secrets in chat.
""".strip()


class GeminiConfigurationError(RuntimeError):
    """Raised when Gemini has not been configured."""


class GeminiAPIError(RuntimeError):
    """Raised when the Gemini API request fails or returns no text."""


def _build_interaction_history(
    history: list[dict[str, Any]] | None,
    current_message: str,
) -> list[dict[str, Any]]:
    """Convert SQLite chat rows into the Interactions API step format."""
    steps: list[dict[str, Any]] = []

    for item in (history or [])[-settings.chat_history_messages :]:
        role = item.get("role")
        content = str(item.get("content", "")).strip()
        if role not in ("user", "assistant") or not content:
            continue

        # Keep unusually long messages from inflating every subsequent request.
        content = content[-settings.chat_history_chars_per_message :]
        step_type = "user_input" if role == "user" else "model_output"
        steps.append(
            {
                "type": step_type,
                "content": [{"type": "text", "text": content}],
            }
        )

    steps.append(
        {
            "type": "user_input",
            "content": [
                {
                    "type": "text",
                    "text": current_message.strip(),
                }
            ],
        }
    )
    return steps


def _extract_output_text(payload: dict[str, Any]) -> str:
    """Extract text from the Interactions API response shape."""
    direct_text = payload.get("output_text")
    if isinstance(direct_text, str) and direct_text.strip():
        return direct_text.strip()

    chunks: list[str] = []
    steps = payload.get("steps", [])
    if isinstance(steps, list):
        for step in reversed(steps):
            if not isinstance(step, dict):
                continue
            if step.get("type") != "model_output":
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


async def generate_online_response(
    message: str,
    history: list[dict[str, Any]] | None = None,
) -> str:
    """Generate a context-aware response with Gemini."""
    if not settings.gemini_api_key:
        raise GeminiConfigurationError(
            "Gemini is not configured. Add GEMINI_API_KEY to the project-root .env file."
        )

    payload = {
        "model": settings.gemini_model,
        "input": _build_interaction_history(history, message),
        "system_instruction": SYSTEM_INSTRUCTION,
        "generation_config": {
            "thinking_level": settings.gemini_thinking_level,
            "max_output_tokens": settings.gemini_max_output_tokens,
        },
        # SQLite remains the source of truth for conversation history.
        "store": False,
    }

    timeout = httpx.Timeout(settings.gemini_timeout_seconds, connect=15.0)
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": settings.gemini_api_key,
    }

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                settings.gemini_api_url,
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            result = response.json()
    except httpx.TimeoutException as exc:
        raise GeminiAPIError(
            "Gemini did not respond before the timeout. Please try again."
        ) from exc
    except httpx.ConnectError as exc:
        raise GeminiAPIError(
            "Could not reach the Gemini API. Check your internet connection."
        ) from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        # Avoid echoing raw provider response bodies, which may contain details
        # that should not be shown in the UI or logs.
        if status in (401, 403):
            detail = "Gemini rejected the API key or the project is not allowed to use this model."
        elif status == 429:
            detail = "Gemini rate limit or quota reached. Check Google AI Studio usage and limits."
        elif status == 404:
            detail = f"Gemini model or API endpoint was not found. Check GEMINI_MODEL ({settings.gemini_model})."
        else:
            detail = f"Gemini returned HTTP {status}. Check the backend logs and API configuration."
        raise GeminiAPIError(detail) from exc
    except httpx.RequestError as exc:
        raise GeminiAPIError("A network error occurred while contacting Gemini.") from exc
    except (ValueError, TypeError) as exc:
        raise GeminiAPIError("Gemini returned an unreadable response.") from exc

    answer = _extract_output_text(result)
    if not answer:
        status = result.get("status", "unknown") if isinstance(result, dict) else "unknown"
        raise GeminiAPIError(
            f"Gemini completed without a text response (status: {status})."
        )

    return answer
