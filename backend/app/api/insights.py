"""Settings, the action log and the figures used to evaluate the prototype."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import require_user
from app.database import records

router = APIRouter(prefix="/api", tags=["Settings and evaluation"])

ALLOWED_PREFERENCES = {"save_history"}


class PreferenceIn(BaseModel):
    key: str = Field(max_length=64)
    value: str = Field(max_length=200)


@router.get("/settings")
async def get_settings(user: dict = Depends(require_user)):
    return {"preferences": records.get_preferences(user["id"])}


@router.put("/settings")
async def put_setting(body: PreferenceIn, user: dict = Depends(require_user)):
    if body.key not in ALLOWED_PREFERENCES:
        raise HTTPException(status_code=400, detail="Unknown setting.")
    if body.key == "save_history" and body.value not in ("true", "false"):
        raise HTTPException(status_code=400, detail="save_history must be true or false.")
    records.set_preference(user["id"], body.key, body.value)
    records.log_action(user["id"], f"setting_{body.key}", "success", detail=body.value)
    return {"preferences": records.get_preferences(user["id"])}


@router.get("/actions")
async def get_actions(limit: int = Query(default=50, ge=1, le=500), user: dict = Depends(require_user)):
    return {"actions": records.list_actions(user["id"], limit)}


@router.get("/metrics/evaluation")
async def evaluation(user: dict = Depends(require_user)):
    """Response times per route, action success rate and rejected requests."""
    return {"latency": records.latency_summary(), "actions": records.action_summary()}
