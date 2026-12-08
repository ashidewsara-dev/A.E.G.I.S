"""Ask "are you sure?" before sensitive actions, and read the answer."""

from __future__ import annotations

import re
import time

CONFIRM_SECONDS = 45

# action name -> what to say in the question
SENSITIVE = {
    "lock": "lock the computer",
    "forget": "delete saved memory notes",
    "task_delete": "delete a task",
    "note_delete": "delete a note",
    "reminder_delete": "delete a reminder",
}

YES = re.compile(r"^(?:yes|yeah|yep|yup|sure|ok|okay|confirm|confirmed|do it|go ahead|proceed|affirmative)(?: please| sir| do it)?$")
NO = re.compile(r"^(?:no|nope|nah|cancel|never ?mind|don'?t|do not|stop|abort|negative)(?: thanks| thank you| please)?$")

_pending: dict[int, tuple[dict, float]] = {}


def needs_confirmation(command: dict) -> bool:
    return command.get("action") in SENSITIVE


def ask(user_id: int, command: dict) -> str:
    _pending[user_id] = (command, time.monotonic() + CONFIRM_SECONDS)
    what = SENSITIVE[command["action"]]
    return f"Are you sure you want me to {what}? Say yes to confirm or no to cancel."


def answer(user_id: int, message: str) -> tuple[str, dict | None]:
    """Read a reply to a pending question.

    Returns ("confirmed", command), ("cancelled", command), or ("none", None)
    when nothing is pending or the message is not a yes/no.
    """
    entry = _pending.get(user_id)
    if entry is None:
        return "none", None
    command, expires = entry
    if time.monotonic() > expires:
        _pending.pop(user_id, None)
        return "none", None
    text = " ".join(message.lower().split()).strip(" .!?,")
    if YES.match(text):
        _pending.pop(user_id, None)
        return "confirmed", command
    if NO.match(text):
        _pending.pop(user_id, None)
        return "cancelled", command
    # Anything else is a new request: the question is dropped.
    _pending.pop(user_id, None)
    return "none", None


def clear(user_id: int | None = None) -> None:
    if user_id is None:
        _pending.clear()
    else:
        _pending.pop(user_id, None)
