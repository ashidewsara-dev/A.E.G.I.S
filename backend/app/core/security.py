"""Local API token: stops web pages and stray programs from driving the assistant."""
import secrets
from fastapi import Header, HTTPException
from .config import config


def api_token() -> str:
    config.data_dir.mkdir(parents=True, exist_ok=True)
    path = config.data_dir / "api_token"
    try:
        with open(path, "x", encoding="utf-8") as handle:
            handle.write(secrets.token_urlsafe(32))
    except FileExistsError:
        pass
    return path.read_text(encoding="utf-8").strip()


def require_token(x_aegis_token: str = Header(default="")) -> None:
    if not secrets.compare_digest(x_aegis_token.encode(), api_token().encode()):
        raise HTTPException(status_code=401, detail="Missing or invalid API token")


def allowed_origin(origin: str | None) -> bool:
    if origin is None:
        return True  # non-browser clients still need the token
    ok = {f"http://{h}:{p}" for h in ("127.0.0.1", "localhost") for p in (config.port, 5173)}
    return origin in ok
