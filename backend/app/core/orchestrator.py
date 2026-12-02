"""Selects Gemini or local Qwen according to the requested AI mode."""

from typing import Any

from app.core.config import settings
from app.services.local_ai import generate_local_response
from app.services.online_ai import (
    GeminiAPIError,
    GeminiConfigurationError,
    generate_online_response,
)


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
    """Generate a response in Local, Online, or Hybrid mode.

    Local: Qwen via Ollama.
    Online: Gemini only; failures are reported instead of silently switching.
    Hybrid: Gemini first, then Qwen if Gemini is unavailable or fails.
    """
    normalized_mode = mode.lower().strip()

    if normalized_mode == "local":
        try:
            return await _local_result(message, normalized_mode, history)
        except RuntimeError as error:
            return {
                "assistant_response": f"Local AI is unavailable. {error}",
                "provider": "ollama_error",
                "model": settings.ollama_model,
                "mode": normalized_mode,
            }

    if normalized_mode not in ("online", "hybrid"):
        return {
            "assistant_response": "Unsupported AI mode. Choose Local, Online, or Hybrid.",
            "provider": "configuration_error",
            "mode": normalized_mode,
        }

    gemini_error: str | None = None
    if settings.gemini_api_key:
        try:
            answer = await generate_online_response(message, history)
            return {
                "assistant_response": answer,
                "provider": "gemini",
                "model": settings.gemini_model,
                "mode": normalized_mode,
            }
        except (GeminiAPIError, GeminiConfigurationError) as error:
            gemini_error = str(error)
    else:
        gemini_error = "Gemini API key is not configured."

    if normalized_mode == "online":
        return {
            "assistant_response": (
                f"Gemini is not available. {gemini_error} "
                "You can add GEMINI_API_KEY to the project-root .env file, "
                "or switch to Local mode."
            ),
            "provider": "gemini_error" if settings.gemini_api_key else "gemini_not_configured",
            "model": settings.gemini_model,
            "mode": normalized_mode,
        }

    # Hybrid mode tries the local engine if Gemini is not configured or fails.
    try:
        return await _local_result(
            message,
            normalized_mode,
            history,
            fallback_reason=gemini_error,
        )
    except RuntimeError as local_error:
        return {
            "assistant_response": (
                "Neither Gemini nor the local AI engine is available. "
                f"Gemini: {gemini_error} Local AI: {local_error}"
            ),
            "provider": "hybrid_error",
            "mode": normalized_mode,
        }
