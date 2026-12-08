import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.automation import router as automation_router
from app.api.chat import router as chat_router
from app.api.deps import require_user
from app.api.events import router as events_router
from app.api.insights import router as insights_router
from app.api.memory import router as memory_router
from app.api.notes import router as notes_router
from app.api.sync import router as sync_router
from app.api.system import router as system_router
from app.api.tasks import router as tasks_router
from app.api.wake import router as wake_router
from app.core.config import settings
from app.database.memory import initialize_database
from app.services.http import close_client
from app.services.local_ai import warm_up_local_model
from app.services.wake_word import wake_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    warm_up = asyncio.create_task(warm_up_local_model())
    yield
    warm_up.cancel()
    wake_service.stop()
    await close_client()


app = FastAPI(
    title=settings.app_name,
    description="Hybrid AI-powered personal assistant",
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(events_router, dependencies=[Depends(require_user)])
app.include_router(memory_router, dependencies=[Depends(require_user)])
app.include_router(automation_router)
app.include_router(system_router)
app.include_router(tasks_router)
app.include_router(notes_router)
app.include_router(sync_router)
app.include_router(insights_router)
app.include_router(wake_router)


@app.get("/")
async def root():
    return {
        "name": settings.app_name,
        "message": "A.E.G.I.S. backend is online.",
        "status": "ready",
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy", "system": settings.app_name}
