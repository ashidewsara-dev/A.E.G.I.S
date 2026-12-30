from fastapi import APIRouter
from ..database.schemas import ChatIn, ConfirmIn
from ..services.assistant import assistant

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", status_code=202)
async def send(body: ChatIn):
    """Submit text; the answer streams over the WebSocket."""
    await assistant.submit(body.text)
    return {"accepted": True}


@router.post("/confirm")
def confirm(body: ConfirmIn):
    return assistant.confirm(body.confirmation_id, body.approve)


@router.post("/new")
def new_conversation():
    assistant.orchestrator.new_conversation()
    return {"ok": True}
