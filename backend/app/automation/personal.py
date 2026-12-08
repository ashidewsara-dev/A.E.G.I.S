"""Voice and text commands for tasks and notes (English).

Examples: "Add a task to buy milk tomorrow at 5 pm", "What are my tasks?",
"Mark buy milk as done", "Delete task buy milk", "Take a note that the exam is on
Friday", "What are my notes?".
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from app.automation.reminders import FORMAT, parse_when
from app.database import records

PREFIX = re.compile(r"^(?:(?:hey |ok |okay )?(?:aegis|jarvis)[, ]+|please |can you |could you |would you )+")

TASK_ADD = re.compile(r"^(?:add|create|make|new)(?: me)?(?: a| an)?(?: new)? (?:task|to-?do)(?: to| for| called| named| that| of)?[:,]? ?(.*)$")
TASK_ADD_LIST = re.compile(r"^(?:add|put) (.+?) (?:to|on) (?:my |the )?(?:task list|to-?do list|tasks)$")
TASK_LIST = re.compile(r"^(?:what are|what's|list|show|read|tell me)(?: me)?(?: all)?(?: of)?(?: my| the)? (?:open )?(?:tasks|to-?dos?|to-?do list)(?: (?:today|for today))?$|^what do i (?:still )?have to do$")
TASK_DONE_A = re.compile(r"^(?:mark|set) (?:the )?(?:task )?(.+?)(?: task)? (?:as )?(?:done|complete|completed|finished)$")
TASK_DONE_B = re.compile(r"^(?:complete|finish|tick off|check off)(?: the)? task (.+)$")
TASK_DELETE = re.compile(r"^(?:delete|remove) (?:the )?task (.+)$|^(?:delete|remove) (?:the )?(.+?) task$")

NOTE_ADD = re.compile(r"^(?:take|make|add|create|save)(?: me)?(?: a| another)?(?: new| quick)? note(?: that| saying| about)?[:,]? ?(.*)$|^note (?:that |down )(.+)$")
NOTE_LIST = re.compile(r"^(?:what are|what's|list|show|read)(?: me)?(?: all)?(?: of)?(?: my| the) notes$")
NOTE_DELETE = re.compile(r"^(?:delete|remove) (?:the )?note (.+)$|^(?:delete|remove) (?:the )?(.+?) note$")


def _clean(message: str) -> str:
    text = " ".join(message.lower().split()).strip(" .!?,")
    text = re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", text)
    text = PREFIX.sub("", text)
    return re.sub(r" please$", "", text)


def _first(match: re.Match) -> str:
    return next((group for group in match.groups() if group), "").strip()


def detect_personal(message: str) -> dict | None:
    text = _clean(message)
    original = " ".join(message.split())

    if TASK_LIST.match(text):
        return {"action": "task_list", "target": ""}
    if NOTE_LIST.match(text):
        return {"action": "note_list", "target": ""}

    match = TASK_DELETE.match(text)
    if match:
        return {"action": "task_delete", "target": _first(match)}
    match = NOTE_DELETE.match(text)
    if match:
        return {"action": "note_delete", "target": _first(match)}

    match = TASK_ADD.match(text) or TASK_ADD_LIST.match(text)
    if match and _first(match):
        return {"action": "task_add", "target": _first(match)}

    match = NOTE_ADD.match(text)
    if match and _first(match):
        # Keep the user's own capital letters and spelling for the note text.
        body = re.split(r"(?i)\bnote(?: that| saying| about| down)?[:,]? ?", original, maxsplit=1)
        content = body[-1].strip(" .") if len(body) > 1 and body[-1].strip() else _first(match)
        return {"action": "note_add", "target": content}

    match = TASK_DONE_A.match(text) or TASK_DONE_B.match(text)
    if match and "reminder" not in text and "event" not in text:
        return {"action": "task_done", "target": _first(match)}
    return None


def spoken_due(due_at: str | None, now: datetime | None = None) -> str:
    if not due_at:
        return ""
    now = now or datetime.now()
    try:
        moment = datetime.strptime(due_at, FORMAT)
    except ValueError:
        return ""
    clock = moment.strftime("%I:%M %p").lstrip("0")
    day = moment.date()
    if day == now.date():
        label = "today"
    elif day == now.date() + timedelta(days=1):
        label = "tomorrow"
    else:
        label = "on " + moment.strftime("%A %d %B")
    return f"{label} at {clock}" if (moment.hour or moment.minute) else label


def _due_from(text: str, now: datetime) -> tuple[str | None, str]:
    day, clock, exact, rest = parse_when(text, now)
    rest = re.sub(r"(?: (?:on|at|for|by|before|due))+$", "", " ".join(rest.split())).strip(" ,")
    if exact:
        return exact.strftime(FORMAT), rest
    if day:
        hour, minute = clock if clock else (0, 0)
        return datetime(day.year, day.month, day.day, hour, minute).strftime(FORMAT), rest
    return None, rest


def _title(text: str) -> str:
    text = re.sub(r"^(?:to|that|for)\b ?", "", text.strip())
    return text[:1].upper() + text[1:200]


def run_personal(command: dict, user_id: int) -> str:
    action, target = command["action"], command["target"].strip()

    if action == "task_add":
        due, rest = _due_from(target, datetime.now())
        title = _title(rest or target)
        records.add_task(user_id, title, due)
        when = spoken_due(due)
        return f"Added the task {title}" + (f", due {when}." if when else ".")

    if action == "task_list":
        tasks = records.list_tasks(user_id, "open")
        if not tasks:
            return "You have no open tasks."
        spoken = []
        for task in tasks[:8]:
            when = spoken_due(task["due_at"])
            spoken.append(f"{task['title']}" + (f", due {when}" if when else ""))
        count = len(tasks)
        more = f" And {count - 8} more." if count > 8 else ""
        return f"You have {count} open task{'s' if count != 1 else ''}. " + ". ".join(spoken) + "." + more

    if action in ("task_done", "task_delete"):
        matches = records.find_tasks(user_id, target, "open" if action == "task_done" else None)
        if not matches:
            return "I found no task matching that."
        if len(matches) > 1:
            return f"That matches {len(matches)} tasks. Please say a little more of the title."
        task = matches[0]
        if action == "task_done":
            records.update_task(user_id, task["id"], status="done")
            return f"Marked {task['title']} as done."
        records.delete_task(user_id, task["id"])
        return f"Deleted the task {task['title']}."

    if action == "note_add":
        note = records.add_note(user_id, _title(target))
        return f"Saved a note: {note['title']}."

    if action == "note_list":
        notes = records.list_notes(user_id)
        if not notes:
            return "You have no notes."
        latest = ". ".join(note["title"] for note in notes[:5])
        count = len(notes)
        return f"You have {count} note{'s' if count != 1 else ''}. Latest: {latest}."

    if action == "note_delete":
        matches = records.find_notes(user_id, target)
        if not matches:
            return "I found no note matching that."
        if len(matches) > 1:
            return f"That matches {len(matches)} notes. Please say a little more."
        records.delete_note(user_id, matches[0]["id"])
        return f"Deleted the note {matches[0]['title']}."

    raise ValueError("Unsupported command.")
