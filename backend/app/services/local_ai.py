"""Local Qwen provider through the Ollama HTTP API."""

from typing import Any

import httpx

from app.core.config import settings


LOCAL_SYSTEM_PROMPT = (
    "You are A.E.G.I.S., a helpful personal AI assistant. "
    "Be friendly, accurate, and concise. Use previous conversation "
    "messages when relevant. Never claim to have performed a computer "
    "action unless an approved A.E.G.I.S. automation tool confirms it."
)


async def generate_local_response(
    message: str,
    history: list[dict[str, Any]] | None = None,
) -> str:
    """Generate a response using the locally installed Ollama model."""
    messages: list[dict[str, str]] = [
        {"role": "system", "content": LOCAL_SYSTEM_PROMPT}
    ]

    if history:
        for item in history[-settings.chat_history_messages :]:
            role = item.get("role")
            content = str(item.get("content", "")).strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content[-settings.chat_history_chars_per_message :]})

    messages.append({"role": "user", "content": message.strip()})

    payload = {
        "model": settings.ollama_model,
        "messages": messages,
        "stream": False,
        "keep_alive": settings.ollama_keep_alive,
        "options": {
            "temperature": 0.6,
            "num_ctx": 2048,
            "num_predict": 256,
        },
    }

    timeout = httpx.Timeout(settings.ollama_timeout_seconds, connect=10.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{settings.ollama_base_url}/api/chat",
                json=payload,
            )
            response.raise_for_status()
            result = response.json()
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

    answer = result.get("message", {}).get("content", "")
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("Ollama returned an empty response.")
    return answer.strip()
