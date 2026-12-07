from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.database.memory import add_fact, delete_fact, list_facts

router = APIRouter(prefix="/api/memory", tags=["Memory"])


class Fact(BaseModel):
    content: str = Field(min_length=1, max_length=300)


@router.get("")
async def get_facts():
    return {"facts": list_facts()}


@router.post("")
async def create_fact(fact: Fact):
    try:
        add_fact(fact.content)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"facts": list_facts()}


@router.delete("/{fact_id}")
async def remove_fact(fact_id: int):
    delete_fact(fact_id)
    return {"facts": list_facts()}
