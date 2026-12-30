"""Environment-based configuration. Secrets come only from backend/.env."""
import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
load_dotenv(BACKEND_DIR / ".env")


class Config:
    host = "127.0.0.1"  # never exposed to the network
    port = int(os.getenv("AEGIS_PORT", "8765"))
    data_dir = Path(os.getenv("AEGIS_DATA_DIR") or BACKEND_DIR / "data")
    frontend_dist = ROOT_DIR / "frontend" / "dist"
    openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
    openai_base_url = (os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    openai_model = os.getenv("OPENAI_MODEL", "gpt-6-luna")
    ollama_url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    ollama_model = os.getenv("OLLAMA_MODEL", "")


config = Config()
