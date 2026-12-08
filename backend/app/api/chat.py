from __future__ import annotations

import asyncio
import json
import time
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import require_user
from app.automation.commands import handle_message
from app.core.config import settings
from app.core.context import context_text
from app.core.orchestrator import generate_response, stream_response
from app.database import records
from app.database.memory import (
    create_conversation,
    conversation_exists,
    save_message,
    get_recent_messages,
    get_all_conversations,
    get_conversation_messages,
    delete_conversation,
    delete_all_conversations,
)

router = APIRouter(prefix="/api/chat", tags=["Chat"], dependencies=[Depends(require_user)])

# When the user turns "save chat history" off, short chats live only in memory.
_temporary: dict[str, list[dict]] = {}
TEMP_PREFIX = "temp-"
TEMP_LIMIT = 12


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    mode: Literal["local", "online", "hybrid"] = "hybrid"
    conversation_id: str | None = Field(default=None, max_length=64)
    web: bool = True


def _route_for(provider: str) -> str:
    if provider in ("claude", "claude_search"):
        return "online"
    if provider == "ollama":
        return "local"
    if provider == "ollama_fallback":
        return "fallback"
    return "other"


class Session:
    """One chat turn: the conversation, its history and where messages are saved."""

    def __init__(self, request: ChatRequest, user: dict):
        self.user_id: int = user["id"]
        self.device_id: str | None = user.get("device_id")
        self.keep = records.history_enabled(self.user_id)
        cid = request.conversation_id
        if self.keep:
            if cid is None:
                cid = create_conversation(user_id=self.user_id)
            elif not conversation_exists(cid, self.user_id):
                raise HTTPException(status_code=404, detail="Conversation not found.")
            self.history = get_recent_messages(cid, limit=settings.chat_history_messages)
        else:
            if cid is None or not cid.startswith(TEMP_PREFIX):
                cid = TEMP_PREFIX + uuid.uuid4().hex
            self.history = list(_temporary.get(cid, []))[-settings.chat_history_messages:]
        self.conversation_id: str = cid
        self.save("user", request.message)

    def save(self, role: str, content: str) -> None:
        content = content.strip()
        if not content:
            return
        if self.keep:
            save_message(self.conversation_id, role, content)
        else:
            turns = _temporary.setdefault(self.conversation_id, [])
            turns.append({"role": role, "content": content})
            del turns[:-TEMP_LIMIT]
            if len(_temporary) > 50:
                _temporary.pop(next(iter(_temporary)))


def _sse(item: dict) -> str:
    return f"data: {json.dumps(item, ensure_ascii=False)}\n\n"


@router.post("/")
async def chat(request: ChatRequest, user: dict = Depends(require_user)):
    session = Session(request, user)
    started = time.perf_counter()
    handled = await asyncio.to_thread(handle_message, request.message, session.user_id, session.device_id)
    if handled:
        result = {
            "assistant_response": handled["answer"],
            "provider": "automation" if handled["status"] != "failed" else "automation_error",
            "model": "A.E.G.I.S. Automation Engine",
            "mode": request.mode,
            "sent_online": False,
        }
        elapsed = (time.perf_counter() - started) * 1000
        records.record_metric(session.user_id, "direct", "automation", elapsed, elapsed, handled["status"] != "failed")
    else:
        context = context_text(session.user_id)
        result = await generate_response(
            message=request.message, mode=request.mode, history=session.history, context=context
        )
        elapsed = (time.perf_counter() - started) * 1000
        failed = result.get("provider") in FAILED_PROVIDERS
        records.record_metric(session.user_id, _route_for(result.get("provider", "")), result.get("provider", ""), None, elapsed, not failed)

    if result.get("provider") not in FAILED_PROVIDERS:
        session.save("assistant", result["assistant_response"])
    return {"conversation_id": session.conversation_id, "user_message": request.message, **result}


FAILED_PROVIDERS = {"ollama_error", "claude_error", "claude_not_configured", "hybrid_error", "configuration_error"}


@router.post("/stream")
async def chat_stream(request: ChatRequest, user: dict = Depends(require_user)):
    """Stream generated text as Server-Sent Events over a POST request."""
    session = Session(request, user)

    async def event_stream():
        yield _sse({"type": "conversation", "conversation_id": session.conversation_id, "history_saved": session.keep})
        started = time.perf_counter()

        handled = await asyncio.to_thread(handle_message, request.message, session.user_id, session.device_id)
        if handled:
            session.save("assistant", handled["answer"])
            elapsed = (time.perf_counter() - started) * 1000
            records.record_metric(session.user_id, "direct", "automation", elapsed, elapsed, handled["status"] != "failed")
            for item in (
                {"type": "meta", "provider": "automation" if handled["status"] != "failed" else "automation_error",
                 "mode": request.mode, "sent_online": False, "action": handled["action"], "status": handled["status"]},
                {"type": "token", "text": handled["answer"]},
                {"type": "done"},
            ):
                yield _sse(item)
            return

        context = context_text(session.user_id)
        full_response: list[str] = []
        provider = "unknown"
        first_ms: float | None = None
        saved = False
        failed = False
        try:
            async for item in stream_response(request.message, request.mode, session.history, web=request.web, context=context):
                kind = item.get("type")
                if kind == "meta":
                    provider = item.get("provider", provider)
                elif kind == "token":
                    if not full_response:
                        first_ms = (time.perf_counter() - started) * 1000
                        print(f"[timing] {provider}: first words after {first_ms / 1000:.1f}s")
                    full_response.append(item["text"])
                elif kind == "error":
                    failed = True
                elif kind == "done":
                    total = (time.perf_counter() - started) * 1000
                    print(f"[timing] {provider}: complete after {total / 1000:.1f}s")
                    records.record_metric(session.user_id, _route_for(provider), provider, first_ms, total, True)
                    answer = "".join(full_response).strip()
                    if answer:
                        session.save("assistant", answer)
                        saved = True
                yield _sse(item)
        finally:
            if failed:
                records.record_metric(session.user_id, _route_for(provider), provider, first_ms, (time.perf_counter() - started) * 1000, False)
            # Keep what was already said if the user interrupts the answer.
            answer = "".join(full_response).strip()
            if answer and not saved:
                session.save("assistant", answer)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/conversations")
async def list_conversations(limit: int = Query(default=50, ge=1, le=200), user: dict = Depends(require_user)):
    conversations = get_all_conversations(limit=limit, user_id=user["id"])
    return {"total": len(conversations), "conversations": conversations}


@router.get("/conversations/{conversation_id}/messages")
async def retrieve_conversation(conversation_id: str, user: dict = Depends(require_user)):
    if not conversation_exists(conversation_id, user["id"]):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"conversation_id": conversation_id, "messages": get_conversation_messages(conversation_id)}


@router.delete("/conversations")
async def remove_all_conversations(user: dict = Depends(require_user)):
    removed = delete_all_conversations(user["id"])
    _temporary.clear()
    records.log_action(user["id"], "history_clear", "success", detail=f"{removed} conversations")
    return {"success": True, "removed": removed}


@router.delete("/conversations/{conversation_id}")
async def remove_conversation(conversation_id: str, user: dict = Depends(require_user)):
    deleted = delete_conversation(conversation_id, user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    records.log_action(user["id"], "history_delete", "success")
    return {"success": True, "message": "Conversation deleted successfully.", "conversation_id": conversation_id}
