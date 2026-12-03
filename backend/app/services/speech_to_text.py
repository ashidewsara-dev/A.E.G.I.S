"""Optional offline Whisper transcription adapted from JARVIS's WhisperSTT.

Whisper is loaded lazily so it does not increase A.E.G.I.S. startup time. The
small model and CPU int8 mode are the default for laptops without a CUDA GPU.
Install the optional dependency with: pip install faster-whisper
"""
from __future__ import annotations

import os
import tempfile
from functools import lru_cache
from pathlib import Path

from app.core.config import settings


@lru_cache(maxsize=1)
def _load_model():
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "Whisper is not installed. Run: python -m pip install faster-whisper"
        ) from exc

    model_name = settings.stt_model
    # CPU/int8 keeps memory use manageable on the A.E.G.I.S. laptop.
    return WhisperModel(model_name, device="cpu", compute_type="int8")


def transcribe_audio_bytes(audio_bytes: bytes, suffix: str = ".webm") -> str:
    """Transcribe uploaded browser audio and return plain text."""
    if not audio_bytes:
        raise ValueError("The uploaded audio is empty.")
    if len(audio_bytes) > settings.stt_max_upload_bytes:
        raise ValueError("Audio upload is too large.")

    safe_suffix = suffix if suffix in {".webm", ".wav", ".mp3", ".m4a", ".ogg", ".mp4"} else ".webm"
    model = _load_model()
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=safe_suffix) as temp_file:
            temp_file.write(audio_bytes)
            temp_path = temp_file.name

        segments, _info = model.transcribe(
            temp_path,
            language=settings.stt_language or None,
            beam_size=1,
            best_of=1,
            condition_on_previous_text=False,
            vad_filter=True,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
    finally:
        if temp_path and os.path.exists(temp_path):
            Path(temp_path).unlink(missing_ok=True)
