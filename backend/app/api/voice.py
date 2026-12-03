"""Voice endpoints adapted from JARVIS speech services."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.core.config import settings
from app.services.speech_to_text import transcribe_audio_bytes
from app.services.text_to_speech import synthesize_speech_sync

router = APIRouter(prefix="/api/voice", tags=["Voice"])


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.get("/status")
async def voice_status():
    return {
        "tts": "edge-tts",
        "tts_available": importlib.util.find_spec("edge_tts") is not None,
        "tts_voice": settings.tts_voice,
        "stt": "faster-whisper" if importlib.util.find_spec("faster_whisper") else "not-installed",
        "stt_model": settings.stt_model,
        "wake_word": "not-enabled-yet",
    }


@router.post("/speak")
async def speak(request: SpeakRequest):
    try:
        audio = await run_in_threadpool(synthesize_speech_sync, request.text)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Speech synthesis failed: {exc}") from exc

    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store", "X-Voice-Engine": "edge-tts"},
    )


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    content_type = (file.content_type or "").lower()
    if not (content_type.startswith("audio/") or content_type in {"video/webm", "application/octet-stream"}):
        raise HTTPException(status_code=415, detail="Please upload an audio recording.")

    audio_bytes = await file.read(settings.stt_max_upload_bytes + 1)
    if len(audio_bytes) > settings.stt_max_upload_bytes:
        raise HTTPException(status_code=413, detail="Audio upload is too large.")

    suffix = Path(file.filename or "recording.webm").suffix.lower()
    try:
        transcript = await run_in_threadpool(transcribe_audio_bytes, audio_bytes, suffix)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not transcribe this recording: {exc}") from exc

    return {"text": transcript, "engine": "faster-whisper", "model": settings.stt_model}
