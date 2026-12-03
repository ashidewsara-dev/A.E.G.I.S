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
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
    gemini_api_url: str = os.getenv(
        "GEMINI_API_URL",
        "https://generativelanguage.googleapis.com/v1beta/interactions",
    ).strip()
    gemini_timeout_seconds: float = float(
        os.getenv("GEMINI_TIMEOUT_SECONDS", "90")
    )
    gemini_max_output_tokens: int = int(
        os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "700")
    )
    gemini_thinking_level: str = os.getenv(
        "GEMINI_THINKING_LEVEL", "low"
    ).strip()

    # Ollama remains available for local-only use and offline fallback.
    ollama_base_url: str = os.getenv(
        "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
    ).rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:3b").strip()
    ollama_timeout_seconds: float = float(
        os.getenv("OLLAMA_TIMEOUT_SECONDS", "180")
    )
    ollama_keep_alive: str = os.getenv("OLLAMA_KEEP_ALIVE", "10m").strip()

    default_ai_mode: str = os.getenv("DEFAULT_AI_MODE", "hybrid").strip()
    chat_history_messages: int = int(os.getenv("CHAT_HISTORY_MESSAGES", "8"))
    chat_history_chars_per_message: int = int(
        os.getenv("CHAT_HISTORY_CHARS_PER_MESSAGE", "2500")
    )

    # JARVIS-inspired voice services. Edge TTS requires an internet connection.
    tts_voice: str = os.getenv("AEGIS_TTS_VOICE", "en-US-GuyNeural").strip()
    tts_max_characters: int = int(os.getenv("AEGIS_TTS_MAX_CHARACTERS", "2000"))
    stt_model: str = os.getenv("AEGIS_STT_MODEL", "base").strip()
    stt_language: str = os.getenv("AEGIS_STT_LANGUAGE", "en").strip()
    stt_max_upload_bytes: int = int(os.getenv("AEGIS_STT_MAX_UPLOAD_MB", "15")) * 1024 * 1024


settings = Settings()


def get_settings() -> Settings:
    """Return the immutable process-wide settings object."""
    return settings
