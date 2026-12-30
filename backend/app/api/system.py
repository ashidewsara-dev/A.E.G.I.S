from fastapi import APIRouter
from ..core.config import config
from ..database.repositories import repo
from ..services import processes, provider_health, system_monitor
from ..websocket.manager import hub
from .activation import agent_status

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/status")
async def status(refresh: bool = False):
    s = repo.get_settings()
    providers = await provider_health.check(s["ai_mode"], s["openai_model"] or config.openai_model,
                                            s["ollama_model"] or config.ollama_model, refresh)
    return {**system_monitor.snapshot(), **providers, "agent": agent_status(),
            "mode": s["ai_mode"], "state": hub.state}


@router.get("/processes")
def running():
    """Closing is done through the chat command, so it always asks for confirmation."""
    return processes.listing()
