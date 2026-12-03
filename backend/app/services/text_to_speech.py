"""Server-side speech synthesis adapted from JARVIS's EdgeTTS engine.

The service returns MP3 bytes to the React client. It does not open or own an
OS audio device, so playback remains controllable by the browser (including
cancellation when the user interrupts A.E.G.I.S.).
"""
from __future__ import annotations

import asyncio

from app.core.config import settings


async def synthesize_speech(text: str) -> bytes:
    """Synthesize English speech with Microsoft Edge TTS and return MP3 bytes."""
    cleaned = " ".join(text.split()).strip()
    if not cleaned:
        raise ValueError("Speech text cannot be empty.")
    if len(cleaned) > settings.tts_max_characters:
        raise ValueError(
            f"Speech text is too long (maximum {settings.tts_max_characters} characters)."
        )

    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError(
            "Edge TTS is not installed. Run: python -m pip install edge-tts"
        ) from exc

    communicate = edge_tts.Communicate(cleaned, settings.tts_voice)
    audio = bytearray()
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio":
            audio.extend(chunk.get("data", b""))

    if not audio:
        raise RuntimeError("The speech provider returned no audio.")
    return bytes(audio)


def synthesize_speech_sync(text: str) -> bytes:
    """Synchronous adapter for FastAPI's worker thread pool."""
    return asyncio.run(synthesize_speech(text))
