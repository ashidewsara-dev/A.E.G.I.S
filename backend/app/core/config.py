"""Centralised application settings for A.E.G.I.S."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


# The .env file lives in the repository root, beside README.md.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "A.E.G.I.S.")
    app_version: str = os.getenv("APP_VERSION", "1.0.0")

    # Gemini is the cloud provider. Keep the key on the backend only.
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    gemini_api_url: str = os.getenv(
        "GEMINI_API_URL",
        "https://generativelanguage.googleapis.com/v1beta/interactions",
    ).strip()
    gemini_timeout_seconds: float = float(
        os.getenv("GEMINI_TIMEOUT_SECONDS", "90")
    )
    gemini_max_output_tokens: int = int(
        os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "500")
    )
    # Empty means automatic: "minimal" for Flash-Lite, "low" for other models.
    gemini_thinking_level: str = os.getenv("GEMINI_THINKING_LEVEL", "").strip()
    # Hybrid mode switches to the local model if Gemini is silent this long.
    gemini_first_token_timeout: float = float(
        os.getenv("GEMINI_FIRST_TOKEN_TIMEOUT", "6")
    )
    # After a Gemini failure, Hybrid goes straight to local for this long.
    gemini_cooldown_seconds: float = float(
        os.getenv("GEMINI_COOLDOWN_SECONDS", "60")
    )

    # Ollama remains available for local-only use and offline fallback.
    ollama_base_url: str = os.getenv(
        "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
    ).rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:3b").strip()
    ollama_timeout_seconds: float = float(
        os.getenv("OLLAMA_TIMEOUT_SECONDS", "180")
    )
    ollama_keep_alive: str = os.getenv("OLLAMA_KEEP_ALIVE", "30m").strip()

    ollama_num_ctx: int = int(os.getenv("OLLAMA_NUM_CTX", "2048"))
    ollama_num_predict: int = int(os.getenv("OLLAMA_NUM_PREDICT", "200"))

    default_ai_mode: str = os.getenv("DEFAULT_AI_MODE", "hybrid").strip()
    chat_history_messages: int = int(os.getenv("CHAT_HISTORY_MESSAGES", "6"))
    chat_history_chars_per_message: int = int(
        os.getenv("CHAT_HISTORY_CHARS_PER_MESSAGE", "600")
    )


settings = Settings()


def get_settings() -> Settings:
    """Return the immutable process-wide settings object."""
    return settings
