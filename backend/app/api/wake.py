from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import require_user
from app.services.wake_word import wake_service

router = APIRouter(prefix="/api/wake", tags=["Wake word"], dependencies=[Depends(require_user)])


class Enable(BaseModel):
    enabled: bool


class Pause(BaseModel):
    paused: bool


@router.get("/status")
async def wake_status():
    return wake_service.status()


@router.post("/enable")
async def wake_enable(body: Enable):
    """Turn the offline wake word listener on or off (the microphone is closed when off)."""
    return wake_service.enable(body.enabled)


@router.post("/pause")
async def wake_pause(body: Pause):
    wake_service.set_paused(body.paused)
    return wake_service.status()


@router.get("/wait")
async def wake_wait(since: int = Query(default=0, ge=0), timeout: float = Query(default=25.0, ge=0, le=30)):
    """Long-poll: returns when "Hey Jarvis" is heard, or after `timeout` seconds."""
    return await wake_service.wait_for_wake(since, timeout)
