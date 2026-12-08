"""Centralised application settings for A.E.G.I.S."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


# The .env file lives in the repository root, beside README.md.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "A.E.G.I.S.")
    app_version: str = os.getenv("APP_VERSION", "2.0.0")

    # Claude (Anthropic) is the cloud provider. Keep the key on the backend only.
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "").strip()
    anthropic_model: str = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5").strip()
    anthropic_api_url: str = os.getenv(
        "ANTHROPIC_API_URL", "https://api.anthropic.com/v1/messages"
    ).strip()
    anthropic_version: str = os.getenv("ANTHROPIC_VERSION", "2023-06-01").strip()
    claude_timeout_seconds: float = float(os.getenv("CLAUDE_TIMEOUT_SECONDS", "60"))
    claude_max_output_tokens: int = int(os.getenv("CLAUDE_MAX_OUTPUT_TOKENS", "400"))
    # Hybrid mode switches to the local model if Claude is silent this long.
    claude_first_token_timeout: float = float(os.getenv("CLAUDE_FIRST_TOKEN_TIMEOUT", "6"))
    # After a Claude failure, Hybrid goes straight to local for this long.
    claude_cooldown_seconds: float = float(os.getenv("CLAUDE_COOLDOWN_SECONDS", "60"))
    # How many web searches Claude may run for one answer (each costs money).
    claude_web_search_max_uses: int = int(os.getenv("CLAUDE_WEB_SEARCH_MAX_USES", "2"))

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

    # Login. Set AEGIS_REQUIRE_AUTH=false only for quick local experiments.
    require_auth: bool = _flag("AEGIS_REQUIRE_AUTH", True)
    # Leave empty: a random key is created once in backend/data/secret.key.
    secret_key: str = os.getenv("AEGIS_SECRET_KEY", "").strip()
    token_days: int = int(os.getenv("AEGIS_TOKEN_DAYS", "7"))

    # Offline wake word ("Hey Jarvis") that runs in the backend.
    wake_enabled: bool = _flag("WAKE_ENABLED", True)
    wake_model: str = os.getenv("WAKE_MODEL", "hey_jarvis").strip()
    # Optional path to your own trained .onnx model, such as "hey aegis".
    wake_model_path: str = os.getenv("WAKE_MODEL_PATH", "").strip()
    wake_threshold: float = float(os.getenv("WAKE_THRESHOLD", "0.5"))
    wake_cooldown_seconds: float = float(os.getenv("WAKE_COOLDOWN_SECONDS", "2.5"))
    # Empty means the default microphone. Run `python -m sounddevice` to list.
    wake_input_device: str = os.getenv("WAKE_INPUT_DEVICE", "").strip()


settings = Settings()


def get_settings() -> Settings:
    """Return the immutable process-wide settings object."""
    return settings
