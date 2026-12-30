import asyncio
from fastapi import APIRouter
from ..services.assistant import assistant
from ..services.text_to_speech import speaker

router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/listen", status_code=202)
async def listen():
    await assistant.listen()
    return {"accepted": True}


@router.post("/stop")
async def stop():
    await assistant.stop()
    return {"ok": True}


def _devices() -> list[dict]:
    try:
        import sounddevice as sd
        apis = sd.query_hostapis()
        return [{"id": d["name"], "name": d["name"]} for d in sd.query_devices()
                if d["max_input_channels"] > 0 and apis[d["hostapi"]]["name"] in ("Windows WASAPI", "MME", "ALSA")]
    except Exception:
        return []


@router.get("/devices")
async def devices():
    found = await asyncio.to_thread(_devices)
    unique = list({d["id"]: d for d in found}.values())
    return {"microphones": unique, "voices": speaker.voices, "tts_available": speaker.available}
