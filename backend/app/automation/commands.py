"""Commands that run directly on this computer, without asking an AI model.

Only the fixed actions listed here can run. AI output is never executed.
"""

import ctypes
import os
import re
from datetime import datetime
from pathlib import Path

from app.automation import confirm
from app.automation.desktop import open_application, open_website
from app.automation.intent import detect_intent
from app.automation.personal import detect_personal, run_personal
from app.automation.reminders import detect_reminder, run_reminder
from app.database import records
from app.database.memory import add_fact, delete_fact, list_facts

# Windows virtual key codes: (code, number of presses)
KEYS = {
    "volume up": (0xAF, 5),
    "increase the volume": (0xAF, 5),
    "volume down": (0xAE, 5),
    "decrease the volume": (0xAE, 5),
    "mute": (0xAD, 1),
    "unmute": (0xAD, 1),
    "play music": (0xB3, 1),
    "pause music": (0xB3, 1),
    "next song": (0xB0, 1),
    "previous song": (0xB1, 1),
}
FOLDERS = ("downloads", "documents", "pictures", "music", "videos", "desktop")
SETTINGS_PAGES = {
    "settings": "ms-settings:",
    "wifi settings": "ms-settings:network-wifi",
    "bluetooth settings": "ms-settings:bluetooth",
    "sound settings": "ms-settings:sound",
    "display settings": "ms-settings:display",
}


def detect_command(message: str) -> dict | None:
    reminder = detect_reminder(message)
    if reminder:
        return reminder
    personal = detect_personal(message)
    if personal:
        return personal

    original = " ".join(message.split()).rstrip(" .!?")
    text = re.sub(r"^(?:please |can you |could you )+", "", original.lower())
    text = re.sub(r" please$", "", text)

    remember = re.match(r"^(?:please )?remember (?:that |this[:,]? )?((?:that|my|i|i'm) .+|.+)$", original, re.I)
    if remember and re.match(r"^(?:please )?remember (?:that|this|my|i |i'm)", original, re.I):
        return {"action": "remember", "target": remember.group(1)}
    if text in ("what do you remember", "what do you remember about me", "show my memory"):
        return {"action": "recall", "target": ""}
    forget = re.match(r"^forget (?:that |about )?(.+)$", text)
    if forget:
        return {"action": "forget", "target": forget.group(1)}
    if text in ("what time is it", "what is the time", "what's the time"):
        return {"action": "time", "target": ""}
    if text in ("what is the date", "what's the date", "what is today's date", "what's today's date"):
        return {"action": "date", "target": ""}
    if text in KEYS:
        return {"action": "key", "target": text}
    if text in ("lock the computer", "lock my computer", "lock the screen", "lock my pc"):
        return {"action": "lock", "target": ""}
    opened = re.match(r"^(?:open|show) (?:my |the )?(.+?)(?: folder)?$", text)
    if opened and opened.group(1) in FOLDERS:
        return {"action": "folder", "target": opened.group(1)}
    if opened and opened.group(1) in SETTINGS_PAGES:
        return {"action": "settings", "target": opened.group(1)}
    return detect_intent(re.sub(r"^(?:can you |could you )+", "", message.strip(), flags=re.I))


def _require_windows():
    if os.name != "nt":
        raise RuntimeError("This action only works on Windows.")


def run_command(command: dict, user_id: int = 0) -> str:
    """Run a detected command and return the sentence to say."""
    action, target = command["action"], command["target"]
    if action.startswith("reminder_"):
        return run_reminder(command)
    if action.startswith(("task_", "note_")):
        return run_personal(command, user_id)
    if action == "open_app":
        return open_application(target)["message"]
    if action == "open_website":
        return open_website(target)["message"]
    if action == "remember":
        add_fact(target)
        return "Noted. I will remember that."
    if action == "recall":
        facts = list_facts()
        if not facts:
            return "I have not been asked to remember anything yet."
        return "Here is what you asked me to remember. " + " ".join(f"{f['content']}." for f in facts)
    if action == "forget":
        words = target.lower()
        matches = [f for f in list_facts() if re.search(rf"\b{re.escape(words)}\b", f["content"].lower())]
        for fact in matches:
            delete_fact(fact["id"])
        return f"Removed {len(matches)} saved note{'s' if len(matches) != 1 else ''}." if matches else "I found no saved note matching that."
    if action == "time":
        return f"It is {datetime.now().strftime('%I:%M %p').lstrip('0')}."
    if action == "date":
        return f"Today is {datetime.now().strftime('%A, %d %B %Y')}."
    _require_windows()
    if action == "key":
        code, presses = KEYS[target]
        for _ in range(presses):
            ctypes.windll.user32.keybd_event(code, 0, 0, 0)
            ctypes.windll.user32.keybd_event(code, 0, 2, 0)
        return "Done."
    if action == "lock":
        ctypes.windll.user32.LockWorkStation()
        return "Locking your computer."
    if action == "folder":
        path = Path.home() / target.title()
        if not path.is_dir():
            raise RuntimeError(f"I could not find your {target} folder.")
        os.startfile(path)
        return f"Opening your {target} folder."
    if action == "settings":
        os.startfile(SETTINGS_PAGES[target])
        return f"Opening {target}."
    raise ValueError("Unsupported command.")


def handle_message(message: str, user_id: int, device_id: str | None = None) -> dict | None:
    """Detect, confirm, run and log a command. Returns None for ordinary chat.

    The result is {"answer": text, "action": name, "status": status}.
    Sensitive actions first ask for a yes, and the choice is written to the log.
    """
    state, pending = confirm.answer(user_id, message)
    if state == "cancelled" and pending:
        records.log_action(user_id, pending["action"], "cancelled", device_id=device_id)
        return {"answer": "Okay, cancelled.", "action": pending["action"], "status": "cancelled"}
    if state == "confirmed" and pending:
        command, confirmed = pending, True
    else:
        command, confirmed = detect_command(message), False
    if command is None:
        return None

    action = command["action"]
    if confirm.needs_confirmation(command) and not confirmed:
        records.log_action(user_id, action, "confirmation_requested", device_id=device_id)
        return {"answer": confirm.ask(user_id, command), "action": action, "status": "confirmation_requested"}

    try:
        answer = run_command(command, user_id)
        status = "success"
    except (ValueError, RuntimeError, OSError) as error:
        answer = f"I couldn't complete that action: {error}"
        status = "failed"
    records.log_action(user_id, action, status, detail=command["target"][:60] if status == "failed" else "", device_id=device_id)
    return {"answer": answer, "action": action, "status": status}
