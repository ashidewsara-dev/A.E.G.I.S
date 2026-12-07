"""Facts and the current time, added to every AI request."""

import sqlite3
from datetime import datetime

from app.database.memory import list_events, list_facts


def context_text() -> str:
    now = datetime.now().strftime("%A %d %B %Y, %H:%M")
    text = f"\n\nCurrent local date and time: {now}."
    try:
        events = list_events(datetime.now().strftime("%Y-%m-%dT%H:%M"))[:10]
    except sqlite3.OperationalError:
        events = []
    if events:
        text += "\nThe user's upcoming calendar events:\n" + "\n".join(
            f"- {event['title']} at {event['due'].replace('T', ' ')}" for event in events
        )
    facts = list_facts()[-30:]
    if facts:
        lines = "\n".join(f"- {fact['content']}" for fact in facts)
        text += (
            "\nThe user asked you to remember these notes, written in their own words "
            "(\"I\" and \"my\" mean the user). Use them only when relevant:\n" + lines
        )
    return text
