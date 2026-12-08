from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import require_user
from app.database import records

router = APIRouter(prefix="/api/sync", tags=["Sync"])


class PushBody(BaseModel):
    tasks: list[dict[str, Any]] = Field(default_factory=list, max_length=500)
    notes: list[dict[str, Any]] = Field(default_factory=list, max_length=500)


@router.get("/changes")
async def sync_changes(since: str | None = Query(default=None, max_length=40), user: dict = Depends(require_user)):
    """Everything that changed after `since` (omit it for a full download)."""
    return records.changes_since(user["id"], since)


@router.post("/push")
async def sync_push(body: PushBody, user: dict = Depends(require_user)):
    """Send changes made on another device. Newer edits win; older ones come back as conflicts."""
    results: list[dict[str, Any]] = []
    for kind, items in (("task", body.tasks), ("note", body.notes)):
        for item in items:
            try:
                outcome = records.apply_remote(user["id"], kind, item)
            except ValueError as error:
                outcome = {"id": str(item.get("id", "")), "result": "error", "detail": str(error)}
            outcome["type"] = kind
            results.append(outcome)
    conflicts = sum(1 for item in results if item["result"] == "conflict")
    errors = sum(1 for item in results if item["result"] == "error")
    records.log_action(
        user["id"], "sync_push",
        "success" if not errors else "failed",
        detail=f"{len(results)} records, {conflicts} conflicts, {errors} errors",
        device_id=user.get("device_id"),
    )
    return {"results": results, "conflicts": conflicts, "server_time": records.now()}
