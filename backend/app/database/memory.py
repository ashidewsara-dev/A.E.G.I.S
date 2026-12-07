
import sqlite3
import uuid

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal


# Store the database inside the backend folder.
BACKEND_DIR = Path(__file__).resolve().parents[2]
DATABASE_DIR = BACKEND_DIR / "data"
DATABASE_PATH = DATABASE_DIR / "aegis_memory.db"

MessageRole = Literal["user", "assistant"]


@contextmanager
def get_connection():
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=10
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

def current_timestamp():
    """Return the current UTC timestamp."""

    return datetime.now(timezone.utc).isoformat()


def initialize_database():
    """Create the conversation and message tables."""

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,

                FOREIGN KEY (conversation_id)
                REFERENCES conversations(id)
                ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_conversation
            ON messages(conversation_id, id)
        """)

    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            )
        """)

    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                due TEXT NOT NULL
            )
        """)

    print("A.E.G.I.S. Memory Database initialized.")


def create_conversation(title: str = "New Conversation") -> str:
    """Create a new conversation and return its ID."""

    conversation_id = str(uuid.uuid4())
    timestamp = current_timestamp()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO conversations (
                id, title, created_at, updated_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                conversation_id,
                title,
                timestamp,
                timestamp
            )
        )

    return conversation_id

def conversation_exists(conversation_id: str) -> bool:
    """Check whether a conversation exists in the database."""

    with get_connection() as connection:
        result = connection.execute(
            "SELECT 1 FROM conversations WHERE id = ?",
            (conversation_id,)
        ).fetchone()

    return result is not None
def save_message(
    conversation_id: str,
    role: MessageRole,
    content: str
):
    """Save a user or assistant message."""

    if role not in ("user", "assistant"):
        raise ValueError("Invalid message role.")

    content = content.strip()

    if not content:
        raise ValueError("Message content cannot be empty.")

    timestamp = current_timestamp()

    with get_connection() as connection:

        conversation = connection.execute(
            "SELECT id, title FROM conversations WHERE id = ?",
            (conversation_id,)
        ).fetchone()

        if conversation is None:
            raise ValueError("Conversation does not exist.")

        connection.execute(
            """
            INSERT INTO messages (
                conversation_id, role, content, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                conversation_id,
                role,
                content,
                timestamp
            )
        )

        # Use the first user message as the conversation title.
        if role == "user" and conversation["title"] == "New Conversation":
            title = content.replace("\n", " ")[:60]

            connection.execute(
                """
                UPDATE conversations
                SET title = ?, updated_at = ?
                WHERE id = ?
                """,
                (title, timestamp, conversation_id)
            )
        else:
            connection.execute(
                """
                UPDATE conversations
                SET updated_at = ?
                WHERE id = ?
                """,
                (timestamp, conversation_id)
            )


def get_recent_messages(
    conversation_id: str,
    limit: int = 12
) -> list[dict]:
    """Retrieve recent messages in chronological order."""

    limit = max(1, min(limit, 100))

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT role, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (conversation_id, limit)
        ).fetchall()

    # Reverse so the oldest message appears first.
    return [
        dict(row)
        for row in reversed(rows)
    ]


def get_all_conversations(
    limit: int = 50
) -> list[dict]:
    """Retrieve recent conversation summaries."""

    limit = max(1, min(limit, 200))

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                c.id,
                c.title,
                c.created_at,
                c.updated_at,
                COUNT(m.id) AS message_count
            FROM conversations c
            LEFT JOIN messages m
                ON c.id = m.conversation_id
            GROUP BY c.id
            ORDER BY c.updated_at DESC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()

    return [
        dict(row)
        for row in rows
    ]


def get_conversation_messages(
    conversation_id: str
) -> list[dict]:
    """Retrieve the complete message history of a conversation."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT role, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id ASC
            """,
            (conversation_id,)
        ).fetchall()

    return [
        dict(row)
        for row in rows
    ]


def delete_conversation(conversation_id: str) -> bool:
    """Delete a conversation and its associated messages."""

    with get_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM conversations WHERE id = ?",
            (conversation_id,)
        )

        return cursor.rowcount > 0


# ------------------------------------------------------------
# Long-term facts that the user asked A.E.G.I.S. to remember
# ------------------------------------------------------------

SECRET_WORDS = ("password", "passcode", "api key", "pin number", "card number")


def add_fact(content: str):
    content = " ".join(content.split()).strip(" .")[:300]
    if not content:
        raise ValueError("There is nothing to remember.")
    if any(word in content.lower() for word in SECRET_WORDS):
        raise ValueError("I don't store passwords, keys or card details.")
    with get_connection() as connection:
        connection.execute(
            "INSERT OR IGNORE INTO facts (content, created_at) VALUES (?, ?)",
            (content, current_timestamp()),
        )


def list_facts() -> list[dict]:
    try:
        with get_connection() as connection:
            rows = connection.execute("SELECT id, content FROM facts ORDER BY id").fetchall()
    except sqlite3.OperationalError:
        return []
    return [dict(row) for row in rows]


def delete_fact(fact_id: int) -> bool:
    with get_connection() as connection:
        return connection.execute("DELETE FROM facts WHERE id = ?", (fact_id,)).rowcount > 0


# ------------------------------------------------------------
# Calendar events and reminders (local time)
# ------------------------------------------------------------

def add_event(title: str, due: str):
    with get_connection() as connection:
        connection.execute("INSERT INTO events (title, due) VALUES (?, ?)", (title, due))


def list_events(since: str) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT id, title, due FROM events WHERE due >= ? ORDER BY due LIMIT 50", (since,)
        ).fetchall()
    return [dict(row) for row in rows]


def delete_event(event_id: int):
    with get_connection() as connection:
        connection.execute("DELETE FROM events WHERE id = ?", (event_id,))
