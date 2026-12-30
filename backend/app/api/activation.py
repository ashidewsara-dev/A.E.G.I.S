import time
from fastapi import APIRouter
from ..database.repositories import repo
from ..database.schemas import ActivationIn
from ..services.assistant import assistant
from ..websocket.manager import hub

router = APIRouter(prefix="/activation", tags=["activation"])
agent = {"seen": float("-inf"), "microphone": False, "message": ""}
test_until = 0.0


def agent_status() -> dict:
    running = time.monotonic() - agent["seen"] < 10
    return {"running": running, "microphone": running and agent["microphone"],
            "message": agent["message"] if running else "Background service is not running"}


def _settings() -> dict:
    row = repo.activation()
    return {k: getattr(row, k) for k in ActivationIn.model_fields}


@router.get("/settings")
def read():
    return _settings()


@router.put("/settings")
def write(body: ActivationIn):
    repo.save_activation(body.model_dump())
    return _settings()


@router.post("/heartbeat")
def heartbeat(body: dict):
    agent.update(seen=time.monotonic(), microphone=bool(body.get("microphone")),
                 message=str(body.get("message", ""))[:200])
    return {**_settings(), "testing": time.monotonic() < test_until}


@router.post("/test")
def test():
    global test_until
    test_until = time.monotonic() + 15
    return {"seconds": 15, "agent": agent_status()}


@router.post("/trigger")
async def trigger():
    """Called by the background service after a double clap."""
    global test_until
    if time.monotonic() < test_until:
        test_until = 0.0
        hub.publish("clap_test", detected=True)
        return {"action": "test"}
    if not _settings()["enabled"]:
        return {"action": "disabled"}
    if assistant.busy:
        return {"action": "busy"}
    await assistant.listen()
    return {"action": "open"}
