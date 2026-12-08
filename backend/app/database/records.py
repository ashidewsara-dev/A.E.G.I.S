"""Accounts, devices, tasks, notes, preferences, the action log and timing records.

These are the tables listed in the project proposal (User, Device, Task, Note,
Preference, ActionLog). Tasks and notes use text IDs, an update time and a
soft-delete marker so that a second device can synchronise them later.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from app.database import memory

TASK_STATUSES = ("open", "done")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_time(value: str) -> datetime:
    """Parse an ISO time; times without a zone are treated as UTC."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def initialize_records() -> None:
    with memory.get_connection() as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                device_type TEXT NOT NULL,
                name TEXT NOT NULL DEFAULT '',
                last_seen TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                due_at TEXT,
                status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'done')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                deleted_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_user ON tasks(user_id, updated_at);

            CREATE TABLE IF NOT EXISTS notes (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                deleted_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_notes_user ON notes(user_id, updated_at);

            CREATE TABLE IF NOT EXISTS preferences (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, key)
            );

            CREATE TABLE IF NOT EXISTS action_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                device_id TEXT,
                action_name TEXT NOT NULL,
                status TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_actions_user ON action_logs(user_id, id);

            CREATE TABLE IF NOT EXISTS request_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                route TEXT NOT NULL,
                provider TEXT NOT NULL DEFAULT '',
                first_token_ms REAL,
                total_ms REAL,
                ok INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
        """)


# ---------------------------------------------------------------- users

def count_users() -> int:
    with memory.get_connection() as connection:
        return connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def create_user(email: str, display_name: str, password_hash: str) -> dict[str, Any]:
    with memory.get_connection() as connection:
        try:
            cursor = connection.execute(
                "INSERT INTO users (email, display_name, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (email.lower().strip(), display_name.strip(), password_hash, now()),
            )
        except sqlite3.IntegrityError as error:
            raise ValueError("An account with that email already exists.") from error
        user_id = cursor.lastrowid
    return get_user(user_id)  # type: ignore[return-value]


def get_user(user_id: int) -> dict[str, Any] | None:
    with memory.get_connection() as connection:
        row = connection.execute(
            "SELECT id, email, display_name, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    return dict(row) if row else None


def get_user_by_email(email: str) -> dict[str, Any] | None:
    """Return the user including the password hash (for login checks only)."""
    with memory.get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM users WHERE email = ?", (email.lower().strip(),)
        ).fetchone()
    return dict(row) if row else None


def claim_legacy_data(user_id: int) -> None:
    """Give conversations saved before accounts existed to this user."""
    with memory.get_connection() as connection:
        connection.execute("UPDATE conversations SET user_id = ? WHERE user_id IS NULL", (user_id,))


# -------------------------------------------------------------- devices

def upsert_device(device_id: str, user_id: int, device_type: str, name: str) -> None:
    device_type = device_type if device_type in ("laptop", "android", "other") else "other"
    with memory.get_connection() as connection:
        connection.execute(
            """
            INSERT INTO devices (id, user_id, device_type, name, last_seen)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                user_id = excluded.user_id, device_type = excluded.device_type,
                name = excluded.name, last_seen = excluded.last_seen
            """,
            (device_id[:64], user_id, device_type, name.strip()[:80], now()),
        )


def list_devices(user_id: int) -> list[dict[str, Any]]:
    with memory.get_connection() as connection:
        rows = connection.execute(
            "SELECT id, device_type, name, last_seen FROM devices WHERE user_id = ? ORDER BY last_seen DESC",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------- tasks

def _clean_title(title: str, limit: int = 200) -> str:
    title = " ".join(str(title).split())[:limit]
    if not title:
        raise ValueError("A title is required.")
    return title


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None


def add_task(
    user_id: int, title: str, due_at: str | None = None,
    task_id: str | None = None, status: str = "open",
) -> dict[str, Any]:
    if status not in TASK_STATUSES:
        raise ValueError("Task status must be open or done.")
    task_id = task_id or str(uuid.uuid4())
    stamp = now()
    with memory.get_connection() as connection:
        connection.execute(
            "INSERT INTO tasks (id, user_id, title, due_at, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (task_id, user_id, _clean_title(title), due_at or None, status, stamp, stamp),
        )
    return get_task(user_id, task_id)  # type: ignore[return-value]


def get_task(user_id: int, task_id: str, include_deleted: bool = False) -> dict[str, Any] | None:
    sql = "SELECT * FROM tasks WHERE id = ? AND user_id = ?"
    if not include_deleted:
        sql += " AND deleted_at IS NULL"
    with memory.get_connection() as connection:
        return _row(connection.execute(sql, (task_id, user_id)).fetchone())


def list_tasks(user_id: int, status: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM tasks WHERE user_id = ? AND deleted_at IS NULL"
    params: list[Any] = [user_id]
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY status = 'done', due_at IS NULL, due_at, created_at"
    with memory.get_connection() as connection:
        return [dict(row) for row in connection.execute(sql, params).fetchall()]


_UNSET = object()


def update_task(
    user_id: int, task_id: str, *, title: Any = _UNSET, due_at: Any = _UNSET, status: Any = _UNSET,
) -> dict[str, Any] | None:
    task = get_task(user_id, task_id)
    if task is None:
        return None
    if title is not _UNSET:
        task["title"] = _clean_title(title)
    if due_at is not _UNSET:
        task["due_at"] = due_at or None
    if status is not _UNSET:
        if status not in TASK_STATUSES:
            raise ValueError("Task status must be open or done.")
        task["status"] = status
    with memory.get_connection() as connection:
        connection.execute(
            "UPDATE tasks SET title = ?, due_at = ?, status = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (task["title"], task["due_at"], task["status"], now(), task_id, user_id),
        )
    return get_task(user_id, task_id)


def delete_task(user_id: int, task_id: str) -> bool:
    stamp = now()
    with memory.get_connection() as connection:
        return connection.execute(
            "UPDATE tasks SET deleted_at = ?, updated_at = ? WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
            (stamp, stamp, task_id, user_id),
        ).rowcount > 0


def find_tasks(user_id: int, text: str, status: str | None = None) -> list[dict[str, Any]]:
    """Tasks whose title contains every word of `text` (case-insensitive)."""
    words = [word for word in text.lower().split() if word]
    if not words:
        return []
    return [
        task for task in list_tasks(user_id, status)
        if all(word in task["title"].lower() for word in words)
    ]


# ---------------------------------------------------------------- notes

def _note_title(content: str) -> str:
    return " ".join(content.split())[:60] or "Note"


def add_note(
    user_id: int, content: str, title: str | None = None, note_id: str | None = None,
) -> dict[str, Any]:
    content = str(content).strip()[:5000]
    if not content and not title:
        raise ValueError("A note needs some text.")
    note_id = note_id or str(uuid.uuid4())
    stamp = now()
    with memory.get_connection() as connection:
        connection.execute(
            "INSERT INTO notes (id, user_id, title, content, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (note_id, user_id, _clean_title(title or _note_title(content), 120), content, stamp, stamp),
        )
    return get_note(user_id, note_id)  # type: ignore[return-value]


def get_note(user_id: int, note_id: str, include_deleted: bool = False) -> dict[str, Any] | None:
    sql = "SELECT * FROM notes WHERE id = ? AND user_id = ?"
    if not include_deleted:
        sql += " AND deleted_at IS NULL"
    with memory.get_connection() as connection:
        return _row(connection.execute(sql, (note_id, user_id)).fetchone())


def list_notes(user_id: int) -> list[dict[str, Any]]:
    with memory.get_connection() as connection:
        rows = connection.execute(
            "SELECT * FROM notes WHERE user_id = ? AND deleted_at IS NULL ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def update_note(
    user_id: int, note_id: str, *, title: Any = _UNSET, content: Any = _UNSET,
) -> dict[str, Any] | None:
    note = get_note(user_id, note_id)
    if note is None:
        return None
    if title is not _UNSET:
        note["title"] = _clean_title(title, 120)
    if content is not _UNSET:
        note["content"] = str(content).strip()[:5000]
    with memory.get_connection() as connection:
        connection.execute(
            "UPDATE notes SET title = ?, content = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (note["title"], note["content"], now(), note_id, user_id),
        )
    return get_note(user_id, note_id)


def delete_note(user_id: int, note_id: str) -> bool:
    stamp = now()
    with memory.get_connection() as connection:
        return connection.execute(
            "UPDATE notes SET deleted_at = ?, updated_at = ? WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
            (stamp, stamp, note_id, user_id),
        ).rowcount > 0


def find_notes(user_id: int, text: str) -> list[dict[str, Any]]:
    words = [word for word in text.lower().split() if word]
    if not words:
        return []
    return [
        note for note in list_notes(user_id)
        if all(word in (note["title"] + " " + note["content"]).lower() for word in words)
    ]


# ---------------------------------------------------------- preferences

DEFAULT_PREFERENCES = {"save_history": "true"}


def get_preferences(user_id: int) -> dict[str, str]:
    with memory.get_connection() as connection:
        rows = connection.execute(
            "SELECT key, value FROM preferences WHERE user_id = ?", (user_id,)
        ).fetchall()
    result = dict(DEFAULT_PREFERENCES)
    result.update({row["key"]: row["value"] for row in rows})
    return result


def set_preference(user_id: int, key: str, value: str) -> None:
    key = key.strip()[:64]
    if not key:
        raise ValueError("A preference name is required.")
    with memory.get_connection() as connection:
        connection.execute(
            """
            INSERT INTO preferences (user_id, key, value, updated_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (user_id, key, str(value)[:200], now()),
        )


def history_enabled(user_id: int) -> bool:
    return get_preferences(user_id).get("save_history", "true").lower() != "false"


# ----------------------------------------------------------- action log

def log_action(
    user_id: int | None, action_name: str, status: str,
    detail: str = "", device_id: str | None = None,
) -> None:
    """Record the outcome of an action. Keep `detail` to the minimum needed."""
    try:
        with memory.get_connection() as connection:
            connection.execute(
                "INSERT INTO action_logs (user_id, device_id, action_name, status, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, device_id, action_name[:60], status[:30], detail[:120], now()),
            )
    except sqlite3.Error as error:  # logging must never break the request
        print(f"Could not write the action log: {error!r}")


def list_actions(user_id: int, limit: int = 50) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 500))
    with memory.get_connection() as connection:
        rows = connection.execute(
            "SELECT id, action_name, status, detail, device_id, created_at FROM action_logs "
            "WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def action_summary() -> dict[str, Any]:
    """Counts used by the evaluation: success rate and rejected requests."""
    with memory.get_connection() as connection:
        rows = connection.execute(
            "SELECT status, COUNT(*) AS n FROM action_logs GROUP BY status"
        ).fetchall()
    counts = {row["status"]: row["n"] for row in rows}
    ok, failed = counts.get("success", 0), counts.get("failed", 0)
    rejected = counts.get("rejected", 0) + counts.get("denied", 0)
    return {
        "counts": counts,
        "task_success_rate": round(100 * ok / (ok + failed), 1) if ok + failed else None,
        "rejected_unauthorized": rejected,
    }


# -------------------------------------------------------------- metrics

def record_metric(
    user_id: int | None, route: str, provider: str,
    first_token_ms: float | None, total_ms: float | None, ok: bool = True,
) -> None:
    try:
        with memory.get_connection() as connection:
            connection.execute(
                "INSERT INTO request_metrics (user_id, route, provider, first_token_ms, total_ms, ok, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, route, provider[:40], first_token_ms, total_ms, 1 if ok else 0, now()),
            )
    except sqlite3.Error as error:
        print(f"Could not write the timing record: {error!r}")


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return ordered[index]


def latency_summary() -> dict[str, Any]:
    """Average, median and 95th percentile response times for each route."""
    with memory.get_connection() as connection:
        rows = connection.execute(
            "SELECT route, first_token_ms, total_ms, ok FROM request_metrics"
        ).fetchall()
    routes: dict[str, dict[str, list[float]]] = {}
    failures: dict[str, int] = {}
    for row in rows:
        bucket = routes.setdefault(row["route"], {"first": [], "total": []})
        if not row["ok"]:
            failures[row["route"]] = failures.get(row["route"], 0) + 1
        if row["first_token_ms"] is not None:
            bucket["first"].append(row["first_token_ms"])
        if row["total_ms"] is not None:
            bucket["total"].append(row["total_ms"])
    summary: dict[str, Any] = {}
    for route, bucket in routes.items():
        entry: dict[str, Any] = {"requests": len(bucket["total"]), "failures": failures.get(route, 0)}
        for label in ("first", "total"):
            values = bucket[label]
            if values:
                entry[f"{label}_avg_ms"] = round(sum(values) / len(values), 1)
                entry[f"{label}_p50_ms"] = round(_percentile(values, 0.5), 1)
                entry[f"{label}_p95_ms"] = round(_percentile(values, 0.95), 1)
        summary[route] = entry
    return summary


# ----------------------------------------------------------------- sync

def changes_since(user_id: int, since: str | None) -> dict[str, Any]:
    """Tasks and notes changed after `since` (deleted ones included, marked)."""
    cutoff = since or "0001-01-01T00:00:00+00:00"
    with memory.get_connection() as connection:
        tasks = connection.execute(
            "SELECT * FROM tasks WHERE user_id = ? AND updated_at > ? ORDER BY updated_at", (user_id, cutoff)
        ).fetchall()
        notes = connection.execute(
            "SELECT * FROM notes WHERE user_id = ? AND updated_at > ? ORDER BY updated_at", (user_id, cutoff)
        ).fetchall()
    return {
        "server_time": now(),
        "tasks": [dict(row) for row in tasks],
        "notes": [dict(row) for row in notes],
    }


def apply_remote(user_id: int, kind: str, record: dict[str, Any]) -> dict[str, Any]:
    """Apply one record sent by another device.

    Rule: the most recent `updated_at` wins. If the server copy is newer, the
    change is not applied and the server copy is returned as a conflict so the
    user can be told.
    """
    if kind not in ("task", "note"):
        raise ValueError("Unknown record type.")
    record_id = str(record.get("id", "")).strip()
    if not record_id or len(record_id) > 64:
        raise ValueError("A record id is required.")
    try:
        remote_time = parse_time(str(record["updated_at"]))
    except (KeyError, ValueError) as error:
        raise ValueError("A valid updated_at time is required.") from error

    table = "tasks" if kind == "task" else "notes"
    getter = get_task if kind == "task" else get_note
    existing = getter(user_id, record_id, include_deleted=True)

    with memory.get_connection() as connection:
        owner = connection.execute(f"SELECT user_id FROM {table} WHERE id = ?", (record_id,)).fetchone()
    if owner is not None and owner["user_id"] != user_id:
        raise ValueError("That record belongs to another account.")

    if existing is not None and parse_time(existing["updated_at"]) >= remote_time:
        return {"id": record_id, "result": "conflict", "server": existing}

    stored_time = remote_time.astimezone(timezone.utc).isoformat()
    deleted_at = stored_time if record.get("deleted") or record.get("deleted_at") else None
    with memory.get_connection() as connection:
        if kind == "task":
            status = record.get("status", "open")
            if status not in TASK_STATUSES:
                raise ValueError("Task status must be open or done.")
            title = _clean_title(record.get("title", ""))
            values = (title, record.get("due_at") or None, status)
            if existing is None:
                connection.execute(
                    "INSERT INTO tasks (id, user_id, title, due_at, status, created_at, updated_at, deleted_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (record_id, user_id, *values, stored_time, stored_time, deleted_at),
                )
            else:
                connection.execute(
                    "UPDATE tasks SET title = ?, due_at = ?, status = ?, updated_at = ?, deleted_at = ? WHERE id = ? AND user_id = ?",
                    (*values, stored_time, deleted_at, record_id, user_id),
                )
        else:
            title = _clean_title(record.get("title", ""), 120)
            content = str(record.get("content", "")).strip()[:5000]
            if existing is None:
                connection.execute(
                    "INSERT INTO notes (id, user_id, title, content, created_at, updated_at, deleted_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (record_id, user_id, title, content, stored_time, stored_time, deleted_at),
                )
            else:
                connection.execute(
                    "UPDATE notes SET title = ?, content = ?, updated_at = ?, deleted_at = ? WHERE id = ? AND user_id = ?",
                    (title, content, stored_time, deleted_at, record_id, user_id),
                )
    return {"id": record_id, "result": "applied"}
