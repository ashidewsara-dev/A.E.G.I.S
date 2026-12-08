from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import require_user
from app.database import records

router = APIRouter(prefix="/api/notes", tags=["Notes"])


class NoteIn(BaseModel):
    title: str = Field(default="", max_length=120)
    content: str = Field(default="", max_length=5000)


class NotePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    content: str | None = Field(default=None, max_length=5000)


def _all(user_id: int):
    return {"notes": records.list_notes(user_id)}


@router.get("")
async def get_notes(user: dict = Depends(require_user)):
    return _all(user["id"])


@router.post("")
async def create_note(body: NoteIn, user: dict = Depends(require_user)):
    try:
        records.add_note(user["id"], body.content, body.title or None)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    records.log_action(user["id"], "note_create", "success", device_id=user.get("device_id"))
    return _all(user["id"])


@router.patch("/{note_id}")
async def change_note(note_id: str, body: NotePatch, user: dict = Depends(require_user)):
    fields = {key: value for key, value in body.model_dump().items() if value is not None}
    try:
        note = records.update_note(user["id"], note_id, **fields)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found.")
    records.log_action(user["id"], "note_update", "success", device_id=user.get("device_id"))
    return _all(user["id"])


@router.delete("/{note_id}")
async def remove_note(note_id: str, user: dict = Depends(require_user)):
    if not records.delete_note(user["id"], note_id):
        raise HTTPException(status_code=404, detail="Note not found.")
    records.log_action(user["id"], "note_delete", "success", device_id=user.get("device_id"))
    return _all(user["id"])
