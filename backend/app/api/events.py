from datetime import datetime, timedelta

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.database.memory import add_event, delete_event, list_events

router = APIRouter(prefix="/api/events", tags=["Events"])
FORMAT = "%Y-%m-%dT%H:%M"


class Event(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    due: datetime


def _upcoming():
    # Keep events visible for an hour after they are due.
    return {"events": list_events((datetime.now() - timedelta(hours=1)).strftime(FORMAT))}


@router.get("")
async def get_events():
    return _upcoming()


@router.post("")
async def create_event(event: Event):
    add_event(event.title.strip(), event.due.strftime(FORMAT))
    return _upcoming()


@router.delete("/{event_id}")
async def remove_event(event_id: int):
    delete_event(event_id)
    return _upcoming()
