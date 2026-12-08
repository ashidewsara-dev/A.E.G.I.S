from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.deps import require_user, user_from_request
from app.core import security
from app.core.config import settings
from app.database import records

router = APIRouter(prefix="/api/auth", tags=["Auth"])


class Credentials(BaseModel):
    email: str = Field(max_length=120)
    password: str = Field(max_length=200)
    display_name: str = Field(default="", max_length=60)
    device_id: str | None = Field(default=None, max_length=64)
    device_name: str = Field(default="Laptop", max_length=80)
    device_type: Literal["laptop", "android", "other"] = "laptop"


def _session(user: dict, body: Credentials) -> dict:
    device_id = body.device_id
    if device_id:
        records.upsert_device(device_id, user["id"], body.device_type, body.device_name)
    return {
        "token": security.create_token(user["id"], device_id),
        "user": {key: user[key] for key in ("id", "email", "display_name")},
    }


@router.get("/status")
async def auth_status():
    return {"auth_required": settings.require_auth, "has_users": records.count_users() > 0}


@router.post("/register")
async def register(body: Credentials, request: Request):
    # The first account can be created by anyone at the laptop. After that,
    # new accounts can only be created by someone who is already signed in.
    if records.count_users() > 0 and user_from_request(request) is None:
        raise HTTPException(status_code=403, detail="Registration is closed. Sign in with your account.")
    try:
        email = security.validate_email(body.email)
        security.validate_password(body.password)
        first_account = records.count_users() == 0
        user = records.create_user(
            email, body.display_name or email.split("@")[0], security.hash_password(body.password)
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if first_account:
        records.claim_legacy_data(user["id"])
    records.log_action(user["id"], "register", "success", device_id=body.device_id)
    return _session(user, body)


@router.post("/login")
async def login(body: Credentials, request: Request):
    email = body.email.strip().lower()
    key = f"{email}|{request.client.host if request.client else ''}"
    if security.login_blocked(key):
        records.log_action(None, "login", "rejected", detail="too many attempts")
        raise HTTPException(status_code=429, detail="Too many failed attempts. Wait a few minutes and try again.")
    row = records.get_user_by_email(email)
    if row is None or not security.verify_password(body.password, row["password_hash"]):
        security.record_login_failure(key)
        records.log_action(row["id"] if row else None, "login", "rejected", detail="wrong email or password")
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    security.clear_login_failures(key)
    records.log_action(row["id"], "login", "success", device_id=body.device_id)
    return _session(row, body)


@router.get("/me")
async def me(user: dict = Depends(require_user)):
    return {
        "user": {key: user[key] for key in ("id", "email", "display_name")},
        "devices": records.list_devices(user["id"]),
        "preferences": records.get_preferences(user["id"]),
    }


@router.post("/logout")
async def logout(user: dict = Depends(require_user)):
    records.log_action(user["id"], "logout", "success", device_id=user.get("device_id"))
    return {"success": True}
