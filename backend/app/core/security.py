"""Password hashing, signed login tokens and login throttling (standard library only)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any

from app.core.config import settings

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1
EMAIL_PATTERN = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
MIN_PASSWORD_LENGTH = 8


# ------------------------------------------------------------ passwords

def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"The password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > 200:
        raise ValueError("The password is too long.")


def validate_email(email: str) -> str:
    email = email.strip().lower()
    if len(email) > 120 or not EMAIL_PATTERN.match(email):
        raise ValueError("Enter a valid email address.")
    return email


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32
    )
    return "scrypt${}${}${}${}${}".format(
        _SCRYPT_N, _SCRYPT_R, _SCRYPT_P,
        base64.b64encode(salt).decode(), base64.b64encode(digest).decode(),
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(
            password.encode("utf-8"), salt=base64.b64decode(salt_b64),
            n=int(n), r=int(r), p=int(p), dklen=32,
        )
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------- tokens

_secret_cache: bytes | None = None


def _secret_path() -> Path:
    from app.database import memory

    return memory.DATABASE_DIR / "secret.key"


def get_secret() -> bytes:
    """The signing key: from the environment, or created once and stored on disk."""
    global _secret_cache
    if settings.secret_key:
        return settings.secret_key.encode("utf-8")
    if _secret_cache is not None:
        return _secret_cache
    path = _secret_path()
    if path.exists():
        _secret_cache = path.read_bytes().strip()
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        _secret_cache = secrets.token_hex(32).encode()
        path.write_bytes(_secret_cache)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return _secret_cache


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def create_token(user_id: int, device_id: str | None = None, days: int | None = None) -> str:
    lifetime = (days if days is not None else settings.token_days) * 86400
    payload = {"uid": user_id, "did": device_id, "exp": int(time.time()) + lifetime}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    signature = _b64(hmac.new(get_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{signature}"


def read_token(token: str) -> dict[str, Any] | None:
    """Return the token's contents, or None if it is forged, damaged or expired."""
    try:
        body, signature = token.split(".")
        expected = _b64(hmac.new(get_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            return None
        payload = json.loads(_unb64(body))
        if int(payload["exp"]) < time.time():
            return None
        int(payload["uid"])
        return payload
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


# ------------------------------------------------------------ throttling

MAX_FAILURES = 5
WINDOW_SECONDS = 300
_failures: dict[str, list[float]] = {}


def login_blocked(key: str) -> bool:
    cutoff = time.time() - WINDOW_SECONDS
    recent = [stamp for stamp in _failures.get(key, []) if stamp > cutoff]
    _failures[key] = recent
    return len(recent) >= MAX_FAILURES


def record_login_failure(key: str) -> None:
    _failures.setdefault(key, []).append(time.time())


def clear_login_failures(key: str) -> None:
    _failures.pop(key, None)
