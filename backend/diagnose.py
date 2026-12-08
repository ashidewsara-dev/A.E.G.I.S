"""Measure where the delay comes from. Run from the backend folder:
    ..\\.venv\\Scripts\\python.exe diagnose.py
"""

import asyncio
import time

import httpx

from app.core.config import settings
from app.services.http import close_client, get_client
from app.services.local_ai import generate_local_response_stream
from app.services.online_ai import generate_online_response_stream


async def measure(name, stream):
    started = time.perf_counter()
    first = None
    text = ""
    try:
        async for chunk in stream:
            first = first or time.perf_counter() - started
            text += chunk
        total = time.perf_counter() - started
        print(f"{name}: first words {first:.1f}s, full answer {total:.1f}s, {len(text)} characters")
    except RuntimeError as error:  # includes ClaudeAPIError
        print(f"{name}: FAILED after {time.perf_counter() - started:.1f}s - {error}")


async def main():
    question = "Say hello in one sentence."
    print(f"Claude model: {settings.anthropic_model} (key set: {bool(settings.anthropic_api_key)})")
    print(f"Local model:  {settings.ollama_model}")
    await measure("Claude", generate_online_response_stream(question))
    await measure("Local, run 1 (may include loading)", generate_local_response_stream(question))
    await measure("Local, run 2 (already loaded)", generate_local_response_stream(question))
    try:
        data = (await get_client().get(f"{settings.ollama_base_url}/api/ps", timeout=5)).json()
        for model in data.get("models", []):
            share = 100 * model.get("size_vram", 0) / max(model.get("size", 1), 1)
            print(f"{model.get('name')}: {share:.0f}% on GPU")
    except (httpx.HTTPError, ValueError) as error:
        print(f"Could not ask Ollama about GPU use: {error!r}")
    await close_client()


asyncio.run(main())
