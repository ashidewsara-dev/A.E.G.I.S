"""Ollama provider."""
import json
import shutil
import httpx
from ..core.config import config
from .base_ai import ProviderError

name = "ollama"
transport: httpx.AsyncBaseTransport | None = None


def _client(timeout: float) -> httpx.AsyncClient:
    # trust_env=False: never send local requests through a system proxy
    return httpx.AsyncClient(base_url=config.ollama_url, transport=transport, trust_env=False,
                             timeout=httpx.Timeout(timeout, connect=3))


async def models() -> list[str] | None:
    """None means Ollama is not running."""
    try:
        async with _client(4) as client:
            response = await client.get("/api/tags")
            response.raise_for_status()
            return [m["name"] for m in response.json().get("models", [])]
    except (httpx.HTTPError, ValueError, KeyError):
        return None


def pick(installed: list[str], wanted: str) -> str | None:
    if not wanted:
        return installed[0] if installed else None
    if wanted in installed:
        return wanted
    return f"{wanted}:latest" if f"{wanted}:latest" in installed else None


async def stream(messages: list[dict], model: str):
    installed = await models()
    if installed is None:
        raise ProviderError("Ollama is not running. Start Ollama and try again."
                            if shutil.which("ollama") else "Ollama is not installed or not running.")
    chosen = pick(installed, model)
    if not chosen:
        raise ProviderError(f"Local model '{model or 'any'}' is not installed. Use: ollama pull qwen2.5:1.5b")
    body = {"model": chosen, "messages": messages, "stream": True, "keep_alive": "30m",
            "options": {"num_ctx": 4096, "num_predict": 400}}
    try:
        # CPU inference: allow a slow first load
        async with _client(180) as client, client.stream("POST", "/api/chat", json=body) as response:
            if response.status_code != 200:
                raise ProviderError(f"Ollama returned error {response.status_code}.")
            done = False
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                chunk = json.loads(line)
                if chunk.get("error"):
                    raise ProviderError("The local model failed to answer.")
                if text := chunk.get("message", {}).get("content"):
                    yield text
                done = done or chunk.get("done", False)
            if not done:
                raise ProviderError("The local response was cut off.")
    except httpx.TimeoutException:
        raise ProviderError("The local model took too long. Try a smaller model.")
    except (httpx.HTTPError, ValueError):
        raise ProviderError("The connection to Ollama failed.")


async def status(model: str) -> dict:
    installed = await models()
    if installed is None:
        return {"ok": False, "installed": bool(shutil.which("ollama")), "models": [], "message": "Not running"}
    chosen = pick(installed, model)
    return {"ok": bool(chosen), "installed": True, "models": installed, "selected": chosen,
            "message": "Ready" if chosen else "Selected model not installed"}
