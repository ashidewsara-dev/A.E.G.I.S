"""Claude (Anthropic) cloud AI provider using the Messages API with streaming."""

from __future__ import annotations

import json
from typing import Any, AsyncIterator

import httpx

from app.core.config import settings
from app.core.context import context_text
from app.services.http import get_client


SYSTEM_INSTRUCTION = """You are A.E.G.I.S. (Artificial Intelligence for Enhanced Guidance and Intelligent Support),
a helpful personal AI assistant. Be accurate, friendly, and clear. Give direct
answers first, then useful detail. When you are unsure, say so. Do not claim to
have performed actions on the user's computer unless an approved A.E.G.I.S. tool
has actually executed and confirmed the action. Never ask the user to reveal API
keys, passwords, or other secrets in chat. Your answers are spoken aloud: start
with a short sentence, use plain text without Markdown, and keep it to a few
sentences unless the user asks for detail.
""".strip()

SEARCH_INSTRUCTION = (
    "\n\nYou may search the web for current facts. Do not announce that you are "
    "searching. Answer in the same short spoken style, without links or citations "
    "in the text."
)


class ClaudeConfigurationError(RuntimeError):
    """Raised when Claude has not been configured."""


class ClaudeAPIError(RuntimeError):
    """Raised when the Claude API request fails or returns no text."""


def _build_messages(
    history: list[dict[str, Any]] | None,
    current_message: str,
) -> list[dict[str, str]]:
    """Convert stored history into a valid Claude conversation.

    Claude needs the conversation to start with the user and to alternate
    roles, so leading assistant turns are dropped and neighbours with the same
    role are merged.
    """
    turns: list[dict[str, str]] = []
    for item in (history or [])[-settings.chat_history_messages :]:
        role = item.get("role")
        content = str(item.get("content", "")).strip()
        if role not in ("user", "assistant") or not content:
            continue
        content = content[-settings.chat_history_chars_per_message :]
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"] += "\n" + content
        elif turns or role == "user":
            turns.append({"role": role, "content": content})

    current = current_message.strip()
    if turns and turns[-1]["role"] == "user":
        turns[-1]["content"] += "\n" + current
    else:
        turns.append({"role": "user", "content": current})
    return turns


def _error_detail(status: int, api_message: str = "") -> str:
    if status == 401:
        return "Claude rejected the API key. Check ANTHROPIC_API_KEY in the .env file."
    if status == 403:
        return "This API key is not allowed to use that Claude model or feature."
    if status == 404:
        return f"The Claude model was not found. Check ANTHROPIC_MODEL ({settings.anthropic_model})."
    if status == 429:
        return "Claude rate limit reached. Please wait a moment and try again."
    if status in (500, 502, 503, 504, 529):
        return "Claude is overloaded or temporarily unavailable."
    if status == 400 and "credit" in api_message.lower():
        return "Your Anthropic credit balance is too low. Add credits in the Anthropic Console."
    if status == 400 and api_message:
        return f"Claude rejected the request: {api_message[:200]}"
    return f"Claude returned HTTP {status}. Check the backend logs and API configuration."


def _collect_search_results(block: dict[str, Any], found: dict[str, Any]) -> None:
    content = block.get("content")
    if not isinstance(content, list):
        return
    for item in content:
        if (
            isinstance(item, dict)
            and item.get("type") == "web_search_result"
            and str(item.get("url", "")).startswith("https://")
        ):
            found.setdefault("sources", {}).setdefault(
                item["url"], str(item.get("title") or "source")
            )


def _handle_event(
    event: dict[str, Any],
    state: dict[str, Any],
    found: dict[str, Any] | None,
) -> str | None:
    """Process one stream event. Returns a text chunk to speak, if any."""
    kind = event.get("type")

    if kind == "error":
        error = event.get("error") or {}
        if error.get("type") == "overloaded_error":
            raise ClaudeAPIError(_error_detail(529))
        raise ClaudeAPIError(str(error.get("message") or "Claude streaming request failed."))

    if kind == "content_block_start":
        block = event.get("content_block") or {}
        block_type = block.get("type")
        if block_type == "text" and state["received_text"]:
            state["need_space"] = True
        elif block_type == "server_tool_use" and found is not None:
            found["searched"] = True
        elif block_type == "web_search_tool_result" and found is not None:
            _collect_search_results(block, found)
        return None

    if kind == "content_block_delta":
        delta = event.get("delta") or {}
        if delta.get("type") == "text_delta":
            chunk = delta.get("text")
            if isinstance(chunk, str) and chunk:
                if state["need_space"] and not chunk[:1].isspace():
                    chunk = " " + chunk
                state["need_space"] = False
                state["received_text"] = True
                return chunk
        elif delta.get("type") == "citations_delta" and found is not None:
            citation = delta.get("citation") or {}
            url = str(citation.get("url", ""))
            if url.startswith("https://"):
                found.setdefault("sources", {}).setdefault(
                    url, str(citation.get("title") or "source")
                )
        return None

    if kind == "message_delta":
        reason = (event.get("delta") or {}).get("stop_reason")
        if reason:
            state["stop_reason"] = reason
    return None


async def generate_online_response_stream(
    message: str,
    history: list[dict[str, Any]] | None = None,
    found: dict[str, Any] | None = None,
    context: str | None = None,
) -> AsyncIterator[str]:
    """Yield text deltas. Passing a "found" dict turns on Claude web search."""
    if not settings.anthropic_api_key:
        raise ClaudeConfigurationError(
            "Claude is not configured. Add ANTHROPIC_API_KEY to the project-root .env file."
        )

    extra = context if context is not None else context_text()
    system = SYSTEM_INSTRUCTION + (SEARCH_INSTRUCTION if found is not None else "") + extra
    # Haiku 5.5 rejects custom temperature/top_p, so only plain settings are sent.
    payload: dict[str, Any] = {
        "model": settings.anthropic_model,
        "max_tokens": settings.claude_max_output_tokens,
        "system": system,
        "messages": _build_messages(history, message),
        "stream": True,
    }
    if found is not None:
        payload["tools"] = [{
            "type": "web_search_20250305",
            "name": "web_search",
            "max_uses": settings.claude_web_search_max_uses,
        }]
    timeout = httpx.Timeout(settings.claude_timeout_seconds, connect=15.0)
    headers = {
        "content-type": "application/json",
        "accept": "text/event-stream",
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": settings.anthropic_version,
    }
    state: dict[str, Any] = {"received_text": False, "need_space": False, "stop_reason": None}

    try:
        async with get_client().stream(
            "POST", settings.anthropic_api_url, headers=headers, json=payload,
            timeout=timeout,
        ) as response:
            if response.is_error:
                body = await response.aread()
                api_message = ""
                try:
                    api_message = str(json.loads(body).get("error", {}).get("message", ""))
                except (ValueError, AttributeError):
                    pass
                raise ClaudeAPIError(_error_detail(response.status_code, api_message))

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
                    chunk = _handle_event(event, state, found)
                    if chunk:
                        yield chunk
                    continue
                if line.startswith("data:"):
                    data_lines.append(line[5:].strip())

            # Process a final data frame even if the stream omitted its blank line.
            if data_lines:
                try:
                    chunk = _handle_event(json.loads("\n".join(data_lines)), state, found)
                except (json.JSONDecodeError, AttributeError):
                    chunk = None
                if chunk:
                    yield chunk

    except httpx.TimeoutException as exc:
        raise ClaudeAPIError("Claude did not respond before the timeout. Please try again.") from exc
    except httpx.ConnectError as exc:
        raise ClaudeAPIError("Could not reach the Claude API. Check your internet connection.") from exc
    except httpx.RequestError as exc:
        raise ClaudeAPIError("A network error occurred while contacting Claude.") from exc

    if not state["received_text"]:
        if state["stop_reason"] == "refusal":
            raise ClaudeAPIError("Claude declined to answer that request.")
        raise ClaudeAPIError("Claude completed without a text response.")


# Keep a complete-response interface available for other backend callers.
async def generate_online_response(
    message: str,
    history: list[dict[str, Any]] | None = None,
    context: str | None = None,
) -> str:
    chunks: list[str] = []
    async for chunk in generate_online_response_stream(message, history, context=context):
        chunks.append(chunk)
    answer = "".join(chunks).strip()
    if not answer:
        raise ClaudeAPIError("Claude completed without a text response.")
    return answer
