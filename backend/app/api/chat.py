from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.orchestrator import generate_response
from app.database.memory import (
    create_conversation,
    conversation_exists,
    save_message,
    get_recent_messages,
    get_all_conversations,
    get_conversation_messages,
    delete_conversation,
)

router = APIRouter(prefix="/api/chat", tags=["Chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    mode: Literal["local", "online", "hybrid"] = "hybrid"
    conversation_id: str | None = None


@router.post("/")
async def chat(request: ChatRequest):
    conversation_id = request.conversation_id

    if conversation_id is None:
        conversation_id = create_conversation()
    elif not conversation_exists(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")

    # History is read before saving the current message, so it is not duplicated.
    history = get_recent_messages(
        conversation_id,
        limit=settings.chat_history_messages,
    )
    save_message(conversation_id, "user", request.message)

    result = await generate_response(
        message=request.message,
        mode=request.mode,
        history=history,
    )

    failed_providers = {
        "ollama_error",
        "gemini_error",
        "gemini_not_configured",
        "hybrid_error",
        "configuration_error",
    }
    if result.get("provider") not in failed_providers:
        save_message(
            conversation_id,
            "assistant",
            result["assistant_response"],
        )

    return {
        "conversation_id": conversation_id,
        "user_message": request.message,
        **result,
    }


@router.get("/conversations")
async def list_conversations(limit: int = Query(default=50, ge=1, le=200)):
    conversations = get_all_conversations(limit=limit)
    return {"total": len(conversations), "conversations": conversations}


@router.get("/conversations/{conversation_id}/messages")
async def retrieve_conversation(conversation_id: str):
    if not conversation_exists(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {
        "conversation_id": conversation_id,
        "messages": get_conversation_messages(conversation_id),
    }


@router.delete("/conversations/{conversation_id}")
async def remove_conversation(conversation_id: str):
    deleted = delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {
        "success": True,
        "message": "Conversation deleted successfully.",
        "conversation_id": conversation_id,
    }
