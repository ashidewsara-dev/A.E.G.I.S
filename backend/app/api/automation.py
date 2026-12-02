
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.automation.desktop import (
    open_application,
    open_website,
)

# Create the API router.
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
async def execute_automation(request: AutomationRequest):
    """Execute an approved desktop automation action."""

    try:
        if request.action == "open_app":
            result = open_application(request.target)

        elif request.action == "open_website":
            result = open_website(request.target)

        else:
            raise HTTPException(
                status_code=400,
                detail="Unsupported automation action.",
            )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except RuntimeError as error:
        raise HTTPException(
            status_code=500,
            detail=str(error),
        ) from error
