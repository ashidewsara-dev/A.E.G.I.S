from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.automation import router as automation_router
from app.api.chat import router as chat_router
from app.api.system import router as system_router
from app.api.voice import router as voice_router
from app.core.config import settings
from app.database.memory import initialize_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield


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

app.include_router(chat_router)
app.include_router(automation_router)
app.include_router(system_router)
app.include_router(voice_router)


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
