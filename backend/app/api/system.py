"""Small diagnostics endpoint used by the dashboard and setup checks."""

import httpx
from fastapi import APIRouter, Depends

from app.api.deps import require_user
from app.core.config import settings
from app.core.metrics import read_metrics

router = APIRouter(prefix="/api/system", tags=["System"], dependencies=[Depends(require_user)])


@router.get("/metrics")
async def system_metrics():
    return read_metrics()


@router.get("/status")
async def system_status():
    ollama_available = False
    ollama_installed_models: list[str] = []

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=2.0)) as client:
            response = await client.get(f"{settings.ollama_base_url}/api/tags")
            response.raise_for_status()
            data = response.json()
            ollama_installed_models = [
                item.get("name", "")
                for item in data.get("models", [])
                if isinstance(item, dict) and item.get("name")
            ]
            ollama_available = True
    except (httpx.HTTPError, ValueError):
        pass

    return {
        "name": "A.E.G.I.S.",
        "status": "healthy",
        "claude": {
            "configured": bool(settings.anthropic_api_key),
            "model": settings.anthropic_model,
        },
        "ollama": {
            "available": ollama_available,
            "model": settings.ollama_model,
            "model_installed": settings.ollama_model in ollama_installed_models,
            "installed_models": ollama_installed_models,
        },
        "default_mode": settings.default_ai_mode,
    }
