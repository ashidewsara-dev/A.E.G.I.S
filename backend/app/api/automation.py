from fastapi import APIRouter
from pydantic import BaseModel, Field
from ..automation import actions
from ..automation.permissions import ALLOWED, SENSITIVE
from ..database.repositories import repo
from ..services.assistant import assistant

router = APIRouter(prefix="/automation", tags=["automation"])


class ActionIn(BaseModel):
    action: str = Field(max_length=40)
    value: str = Field(default="", max_length=300)


@router.get("")
def catalogue():
    return {"apps": sorted(actions.APPS), "sites": sorted(actions.SITES), "folders": sorted(actions.folders()),
            "sensitive": sorted(SENSITIVE), "actions": sorted(ALLOWED), "log": repo.action_logs()}


@router.post("/run")
def run(body: ActionIn):
    return assistant.orchestrator.execute(body.action, body.value.lower() if body.action != "search_google" else body.value)
