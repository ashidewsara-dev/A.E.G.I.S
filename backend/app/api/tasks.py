from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import require_user
from app.database import records

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])
FORMAT = "%Y-%m-%dT%H:%M"


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    due_at: datetime | None = None


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    due_at: datetime | None = None
    clear_due: bool = False
    status: Literal["open", "done"] | None = None


def _all(user_id: int):
    return {"tasks": records.list_tasks(user_id)}


@router.get("")
async def get_tasks(user: dict = Depends(require_user)):
    return _all(user["id"])


@router.post("")
async def create_task(body: TaskIn, user: dict = Depends(require_user)):
    try:
        records.add_task(user["id"], body.title, body.due_at.strftime(FORMAT) if body.due_at else None)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    records.log_action(user["id"], "task_create", "success", device_id=user.get("device_id"))
    return _all(user["id"])


@router.patch("/{task_id}")
async def change_task(task_id: str, body: TaskPatch, user: dict = Depends(require_user)):
    fields: dict = {}
    if body.title is not None:
        fields["title"] = body.title
    if body.status is not None:
        fields["status"] = body.status
    if body.clear_due:
        fields["due_at"] = None
    elif body.due_at is not None:
        fields["due_at"] = body.due_at.strftime(FORMAT)
    try:
        task = records.update_task(user["id"], task_id, **fields)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    records.log_action(user["id"], "task_update", "success", device_id=user.get("device_id"))
    return _all(user["id"])


@router.delete("/{task_id}")
async def remove_task(task_id: str, user: dict = Depends(require_user)):
    if not records.delete_task(user["id"], task_id):
        raise HTTPException(status_code=404, detail="Task not found.")
    records.log_action(user["id"], "task_delete", "success", device_id=user.get("device_id"))
    return _all(user["id"])
