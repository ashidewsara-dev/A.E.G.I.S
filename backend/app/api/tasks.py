from datetime import datetime
from typing import Literal
from fastapi import APIRouter, HTTPException
from ..database.models import Task
from ..database.repositories import repo
from ..database.schemas import TaskIn, TaskOut

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskOut])
def search(view: Literal["all", "pending", "completed", "overdue"] = "all", q: str = ""):
    return repo.tasks(view, q)


@router.post("", response_model=TaskOut, status_code=201)
def create(body: TaskIn):
    return repo.create(Task, **body.model_dump())


@router.put("/{task_id}", response_model=TaskOut)
def update(task_id: int, body: TaskIn, base: datetime | None = None):
    current = repo.get(Task, task_id)
    if base and current and current.updated_at != base:
        raise HTTPException(409, "This was changed on another device. Refresh and try again.")
    row = repo.update(Task, task_id, **body.model_dump())
    if not row:
        raise HTTPException(404, "Task not found")
    return row


@router.delete("/{task_id}", status_code=204)
def delete(task_id: int, confirm: bool = False):
    if not confirm:
        raise HTTPException(409, "Deletion requires confirm=true")
    if not repo.remove(Task, task_id):
        raise HTTPException(404, "Task not found")
    repo.log_action("delete_task", "success")
