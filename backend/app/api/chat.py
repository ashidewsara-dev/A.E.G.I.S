from __future__ import annotations

import asyncio
import json
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.automation.intent import detect_intent
from app.automation.desktop import open_application, open_website
from app.core.config import settings
from app.core.orchestrator import generate_response, stream_response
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


def _prepare_chat(request: ChatRequest):
    conversation_id = request.conversation_id
    if conversation_id is None:
        conversation_id = create_conversation()
    elif not conversation_exists(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    history = get_recent_messages(conversation_id, limit=settings.chat_history_messages)
    save_message(conversation_id, "user", request.message)
    return conversation_id, history


@router.post("/")
async def chat(request: ChatRequest):
    conversation_id, history = _prepare_chat(request)
    automation_intent = detect_intent(request.message)
    if automation_intent:
        try:
            if automation_intent["action"] == "open_app":
                action_result = await asyncio.to_thread(open_application, automation_intent["target"])
            elif automation_intent["action"] == "open_website":
                action_result = await asyncio.to_thread(open_website, automation_intent["target"])
            else:
                raise ValueError("Unsupported automation action.")
            result = {"assistant_response": action_result["message"], "provider": "automation", "model": "A.E.G.I.S. Automation Engine", "mode": request.mode, "automation": action_result}
        except (ValueError, RuntimeError) as error:
            result = {"assistant_response": f"I couldn't complete that action: {error}", "provider": "automation_error", "mode": request.mode}
    else:
        result = await generate_response(message=request.message, mode=request.mode, history=history)

    failed_providers = {"ollama_error", "gemini_error", "gemini_not_configured", "hybrid_error", "configuration_error"}
    if result.get("provider") not in failed_providers:
        save_message(conversation_id, "assistant", result["assistant_response"])
    return {"conversation_id": conversation_id, "user_message": request.message, **result}


@router.post("/stream")
async def chat_stream(request: ChatRequest):
    """Stream generated text as Server-Sent Events over a POST request."""
    conversation_id, history = _prepare_chat(request)
    automation_intent = detect_intent(request.message)

    async def event_stream():
        full_response: list[str] = []
        yield f"data: {json.dumps({'type': 'conversation', 'conversation_id': conversation_id})}\n\n"

        if automation_intent:
            try:
                if automation_intent["action"] == "open_app":
                    action_result = await asyncio.to_thread(open_application, automation_intent["target"])
                elif automation_intent["action"] == "open_website":
                    action_result = await asyncio.to_thread(open_website, automation_intent["target"])
                else:
                    raise ValueError("Unsupported automation action.")
                result = {"message": action_result["message"], "provider": "automation", "model": "A.E.G.I.S. Automation Engine"}
            except (ValueError, RuntimeError) as error:
                result = {"message": f"I couldn't complete that action: {error}", "provider": "automation_error", "model": "A.E.G.I.S. Automation Engine"}
            yield f"data: {json.dumps({'type': 'meta', 'provider': result['provider'], 'model': result['model'], 'mode': request.mode})}\n\n"
            full_response.append(result["message"])
            yield f"data: {json.dumps({'type': 'token', 'text': result['message']})}\n\n"
            if result["provider"] == "automation":
                save_message(conversation_id, "assistant", result["message"])
                yield f"data: {json.dumps({'type': 'done'})}\n\n"
            else:
                yield f"data: {json.dumps({'type': 'error', 'message': result['message']})}\n\n"
            return

        started = time.perf_counter()
        provider = "unknown"
        saved = False
        try:
            async for item in stream_response(request.message, request.mode, history):
                if item.get("type") == "meta":
                    provider = item.get("provider", provider)
                elif item.get("type") == "token":
                    if not full_response:
                        print(f"[timing] {provider}: first words after {time.perf_counter() - started:.1f}s")
                    full_response.append(item["text"])
                elif item.get("type") == "done":
                    print(f"[timing] {provider}: complete after {time.perf_counter() - started:.1f}s")
                    answer = "".join(full_response).strip()
                    if answer:
                        save_message(conversation_id, "assistant", answer)
                        saved = True
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
        finally:
            # Keep what was already said if the user interrupts the answer.
            answer = "".join(full_response).strip()
            if answer and not saved:
                save_message(conversation_id, "assistant", answer)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/conversations")
async def list_conversations(limit: int = Query(default=50, ge=1, le=200)):
    conversations = get_all_conversations(limit=limit)
    return {"total": len(conversations), "conversations": conversations}


@router.get("/conversations/{conversation_id}/messages")
async def retrieve_conversation(conversation_id: str):
    if not conversation_exists(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"conversation_id": conversation_id, "messages": get_conversation_messages(conversation_id)}


@router.delete("/conversations/{conversation_id}")
async def remove_conversation(conversation_id: str):
    deleted = delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"success": True, "message": "Conversation deleted successfully.", "conversation_id": conversation_id}
