
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import require_user
from app.database import records
from app.automation.desktop import (
    open_application,
    open_website,
)


router = APIRouter(
    prefix="/api/automation",
    tags=["Automation"],
)


class AutomationRequest(BaseModel):
    action: Literal["open_app", "open_website"]

    target: str = Field(
        min_length=1,
        max_length=2048,
    )


@router.post("/execute")
async def execute_automation(request: AutomationRequest, user: dict = Depends(require_user)):
    """Execute an approved desktop automation action."""

    try:
        if request.action == "open_app":
            result = open_application(request.target)

        else:
            result = open_website(request.target)

        records.log_action(user["id"], request.action, "success", detail=request.target[:60], device_id=user.get("device_id"))
        return result

    except ValueError as error:
        records.log_action(user["id"], request.action, "rejected", detail=request.target[:60], device_id=user.get("device_id"))
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except RuntimeError as error:
        records.log_action(user["id"], request.action, "failed", detail=request.target[:60], device_id=user.get("device_id"))
        raise HTTPException(
            status_code=500,
            detail=str(error),
        ) from error
