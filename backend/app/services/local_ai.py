"""Local Qwen provider through the Ollama HTTP API."""

from __future__ import annotations

import json
from typing import Any, AsyncIterator

import httpx

from app.core.config import settings
from app.core.context import context_text
from app.services.http import get_client


LOCAL_SYSTEM_PROMPT = (
    "You are A.E.G.I.S., a helpful personal AI assistant. "
    "Be friendly, accurate, and concise. Use previous conversation "
    "messages when relevant. Never claim to have performed a computer "
    "action unless an approved A.E.G.I.S. automation tool confirms it. "
    "Your answers are spoken aloud: start with a short sentence, use plain "
    "text, and answer in at most three sentences unless asked for detail."
)


def _build_messages(
    message: str,
    history: list[dict[str, Any]] | None,
    context: str | None = None,
) -> list[dict[str, str]]:
    extra = context if context is not None else context_text()
    messages = [{"role": "system", "content": LOCAL_SYSTEM_PROMPT + extra}]
    if history:
        for item in history[-settings.chat_history_messages :]:
            role = item.get("role")
            content = str(item.get("content", "")).strip()
            if role in ("user", "assistant") and content:
                messages.append({
                    "role": role,
                    "content": content[-settings.chat_history_chars_per_message :],
                })
    messages.append({"role": "user", "content": message.strip()})
    return messages


def _options() -> dict[str, Any]:
    return {
        "temperature": 0.6,
        "num_ctx": settings.ollama_num_ctx,
        "num_predict": settings.ollama_num_predict,
    }


async def warm_up_local_model() -> None:
    """Load Qwen at startup so the first question does not pay the loading time."""
    payload = {
        "model": settings.ollama_model,
        "messages": [
            {"role": "system", "content": LOCAL_SYSTEM_PROMPT},
            {"role": "user", "content": "hi"},
        ],
        "stream": False,
        "keep_alive": settings.ollama_keep_alive,
        "options": {**_options(), "num_predict": 1},
    }
    try:
        response = await get_client().post(
            f"{settings.ollama_base_url}/api/chat",
            json=payload,
            timeout=settings.ollama_timeout_seconds,
        )
        response.raise_for_status()
        print("Local model is loaded and ready.")
    except httpx.HTTPError as error:
        print(f"Local model warm-up skipped: {error!r}")


async def generate_local_response_stream(
    message: str,
    history: list[dict[str, Any]] | None = None,
    context: str | None = None,
) -> AsyncIterator[str]:
    """Yield Qwen text chunks as Ollama produces them."""
    payload = {
        "model": settings.ollama_model,
        "messages": _build_messages(message, history, context),
        "stream": True,
        "keep_alive": settings.ollama_keep_alive,
        "options": _options(),
    }
    timeout = httpx.Timeout(settings.ollama_timeout_seconds, connect=10.0)
    received_text = False
    try:
        async with get_client().stream(
            "POST", f"{settings.ollama_base_url}/api/chat", json=payload,
            timeout=timeout,
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if item.get("error"):
                    raise RuntimeError(str(item["error"]))
                content = item.get("message", {}).get("content", "")
                if isinstance(content, str) and content:
                    received_text = True
                    yield content
                if item.get("done"):
                    break
    except httpx.ConnectError as exc:
        raise RuntimeError(
            "Cannot connect to Ollama. Start the Ollama application and try again."
        ) from exc
    except httpx.TimeoutException as exc:
        raise RuntimeError(
            "The local AI took too long to respond. Try a shorter question."
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"Ollama returned HTTP {exc.response.status_code}. Check the local model."
        ) from exc
    except httpx.RequestError as exc:
        raise RuntimeError("A network error occurred while contacting Ollama.") from exc

    if not received_text:
        raise RuntimeError("Ollama returned an empty response.")


async def generate_local_response(
    message: str,
    history: list[dict[str, Any]] | None = None,
    context: str | None = None,
) -> str:
    chunks: list[str] = []
    async for chunk in generate_local_response_stream(message, history, context):
        chunks.append(chunk)
    answer = "".join(chunks).strip()
    if not answer:
        raise RuntimeError("Ollama returned an empty response.")
    return answer
