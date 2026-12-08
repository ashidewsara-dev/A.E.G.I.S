"""Shared request dependencies: who is calling, and are they signed in?"""

from __future__ import annotations

import secrets
import time
from typing import Any

from fastapi import HTTPException, Request

from app.core import security
from app.core.config import settings
from app.database import records

LOCAL_EMAIL = "local@aegis.local"
_local_user: dict[str, Any] | None = None
_last_rejected_log: dict[str, float] = {}


def get_local_user() -> dict[str, Any]:
    """The single built-in account used when AEGIS_REQUIRE_AUTH is false."""
    global _local_user
    if _local_user is None or records.get_user(_local_user["id"]) is None:
        row = records.get_user_by_email(LOCAL_EMAIL)
        if row is None:
            records.create_user(LOCAL_EMAIL, "Local user", security.hash_password(secrets.token_hex(16)))
            row = records.get_user_by_email(LOCAL_EMAIL)
        records.claim_legacy_data(row["id"])
        _local_user = {key: row[key] for key in ("id", "email", "display_name", "created_at")}
    return dict(_local_user)


def bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    return header[7:].strip() if header.lower().startswith("bearer ") else ""


def user_from_request(request: Request) -> dict[str, Any] | None:
    """Return the signed-in user, or None if the request has no valid token."""
    if not settings.require_auth:
        user = get_local_user()
        user["device_id"] = None
        return user
    token = bearer_token(request)
    payload = security.read_token(token) if token else None
    user = records.get_user(int(payload["uid"])) if payload else None
    if user is None:
        return None
    user["device_id"] = payload.get("did")
    return user


def require_user(request: Request) -> dict[str, Any]:
    user = user_from_request(request)
    if user is None:
        # Log rejected requests, but not more than once a minute per path.
        key = f"{request.method} {request.url.path}"
        if time.time() - _last_rejected_log.get(key, 0) > 60:
            _last_rejected_log[key] = time.time()
            records.log_action(None, "api_request", "rejected", detail=key)
        raise HTTPException(
            status_code=401, detail="Please sign in.", headers={"WWW-Authenticate": "Bearer"}
        )
    return user
