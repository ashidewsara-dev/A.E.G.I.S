from datetime import datetime
from fastapi import APIRouter, HTTPException
from ..database.models import Note
from ..database.repositories import repo
from ..database.schemas import NoteIn, NoteOut

router = APIRouter(prefix="/notes", tags=["notes"])


@router.get("", response_model=list[NoteOut])
def search(q: str = "", category: str = ""):
    return repo.notes(q, category)


@router.post("", response_model=NoteOut, status_code=201)
def create(body: NoteIn):
    return repo.create(Note, **body.model_dump())


@router.put("/{note_id}", response_model=NoteOut)
def update(note_id: int, body: NoteIn, base: datetime | None = None):
    current = repo.get(Note, note_id)
    if base and current and current.updated_at != base:
        raise HTTPException(409, "This was changed on another device. Refresh and try again.")
    row = repo.update(Note, note_id, **body.model_dump())
    if not row:
        raise HTTPException(404, "Note not found")
    return row


@router.delete("/{note_id}", status_code=204)
def delete(note_id: int, confirm: bool = False):
    if not confirm:
        raise HTTPException(409, "Deletion requires confirm=true")
    if not repo.remove(Note, note_id):
        raise HTTPException(404, "Note not found")
    repo.log_action("delete_note", "success")
