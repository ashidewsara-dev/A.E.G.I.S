import asyncio
import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import mobile
from .api import activation, automation, chat, history, notes, pairing, settings, system, tasks, voice
from .services import pairing as phones
from .core.config import config
from .core.security import allowed_origin, api_token, require_token
from .database.database import init_db
from .services import reminders
from .services.text_to_speech import speaker
from .websocket.manager import hub


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    api_token()
    hub.loop = asyncio.get_running_loop()
    speaker.start()
    job = asyncio.create_task(reminders.loop())
    if phones.any_paired():
        mobile.start()
    yield
    job.cancel()
    await mobile.stop()


app = FastAPI(title="A.E.G.I.S.", version="1.0.0", lifespan=lifespan)
# Rejects DNS-rebinding attacks: only localhost host names are served.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

for module in (pairing, chat, voice, activation, automation, notes, tasks, history, system, settings):
    app.include_router(module.router, prefix="/api", dependencies=[Depends(require_token)])


@app.exception_handler(Exception)
async def unexpected(_: Request, __: Exception):
    return JSONResponse({"detail": "Internal error. See the server log."}, status_code=500)


@app.get("/health")
def health():
    return {"status": "ok", "app": "aegis"}


@app.websocket("/ws")
async def websocket(ws: WebSocket):
    if not allowed_origin(ws.headers.get("origin")):
        await ws.close(code=1008)
        return
    await ws.accept()
    try:  # the token is the first message, so it never appears in URLs or logs
        first = await asyncio.wait_for(ws.receive_text(), 5)
        if not secrets.compare_digest(first.encode(), api_token().encode()):
            await ws.close(code=1008)
            return
        await hub.connect(ws)
        while True:
            await ws.receive_text()
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    finally:
        hub.clients.discard(ws)


def _index() -> str:
    path = config.frontend_dist / "index.html"
    if not path.is_file():
        return "<h1>A.E.G.I.S.</h1><p>Build the dashboard first: cd frontend; npm install; npm run build</p>"
    meta = f'<meta name="aegis-token" content="{api_token()}">'
    return path.read_text(encoding="utf-8").replace("</head>", meta + "</head>")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard():
    return HTMLResponse(_index(), headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


if config.frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=config.frontend_dist), name="static")
