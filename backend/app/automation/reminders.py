"""Voice and text commands for the calendar and reminders (English).

Examples: "Remind me to call Amma at 5 pm", "Remind me in 10 minutes to drink water",
"Add event project presentation on December 10 at 10 am", "What are my reminders?",
"Cancel the dance practice reminder".
"""

import re
import time
from datetime import date, datetime, timedelta

from app.database.memory import add_event, delete_event, list_events

FORMAT = "%Y-%m-%dT%H:%M"
MONTHS = ("january february march april may june july august september "
          "october november december").split()
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
NUMBERS = {word: i for i, word in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), 1)}
NUMBERS.update({"fifteen": 15, "twenty": 20, "thirty": 30, "forty five": 45})

# A question waiting for an answer, such as "When should I remind you?"
_pending: dict | None = None
PENDING_SECONDS = 120

CREATE = re.compile(
    r"^(?:remind me\b|(?:set|create|add|make)(?: me)?(?: a| an)?(?: new)? reminder\b|"
    r"(?:add|create|schedule|set)(?: a| an)?(?: new)? (?:calendar )?event\b|"
    r"schedule(?: a| an)?\b|add\b(?=.* to (?:my |the )?calendar))"
)


def _normalise(message: str) -> str:
    text = " ".join(message.lower().split()).strip(" .!?,")
    text = re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", text)  # "5 p.m." -> "5 pm"
    text = re.sub(r"^(?:(?:hey |ok )?aegis[, ]+|please |can you |could you )+", "", text)
    text = re.sub(r" please$", "", text)
    text = text.replace("half an hour", "30 minutes")
    words = "|".join(sorted(NUMBERS, key=len, reverse=True))
    # Turn spoken numbers into digits only where they describe a time.
    text = re.sub(rf"\b(at|in) ({words})\b", lambda m: f"{m[1]} {NUMBERS[m[2]]}", text)
    return re.sub(r"\bin (?:a|an) (minute|hour|day|week)\b", r"in 1 \1", text)


def parse_when(text: str, now: datetime) -> tuple[date | None, tuple[int, int] | None, datetime | None, str]:
    """Return (day, (hour, minute), exact moment, text without the time words)."""
    def take(pattern: str):
        nonlocal text
        match = re.search(pattern, text)
        if match:
            text = text[:match.start()] + " " + text[match.end():]
        return match

    relative = take(r"\b(?:in|after) (\d+) ?(minutes?|mins?|hours?|days?|weeks?)\b")
    if relative:
        amount, unit = int(relative[1]), relative[2][0]
        delta = {"m": timedelta(minutes=amount), "h": timedelta(hours=amount),
                 "d": timedelta(days=amount), "w": timedelta(weeks=amount)}[unit]
        return None, None, now + delta, " ".join(text.split())

    day = None
    default_time = None
    months = "|".join(MONTHS)
    named = take(rf"\b(?:on )?(?:the )?(?:(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({months})|({months}) (\d{{1,2}})(?:st|nd|rd|th)?)(?:,? (\d{{4}}))?\b")
    if named:
        number = int(named[1] or named[4])
        month = MONTHS.index(named[2] or named[3]) + 1
        year = int(named[5] or now.year)
        day = date(year, month, number)  # ValueError for dates such as 31 June
        if not named[5] and day < now.date():
            day = date(year + 1, month, number)
    elif take(r"\bday after tomorrow\b"):
        day = now.date() + timedelta(days=2)
    elif found := take(r"\btomorrow(?: (morning|afternoon|evening|night))?\b"):
        day = now.date() + timedelta(days=1)
        default_time = found[1]
    elif found := take(r"\b(?:tonight|(?:today|this) (morning|afternoon|evening)|today)\b"):
        day = now.date()
        default_time = "night" if found[0] == "tonight" else found[1]
    elif found := take(rf"\b(?:on |next |this )?({'|'.join(DAYS)})\b"):
        ahead = (DAYS.index(found[1]) - now.weekday()) % 7 or 7
        day = now.date() + timedelta(days=ahead)

    clock = None
    if take(r"\b(?:at )?noon\b"):
        clock = (12, 0)
    elif take(r"\b(?:at )?midnight\b"):
        clock = (0, 0)
    else:
        found = (take(r"\b(?:at )?(\d{1,2})(?:[:.](\d{2}))? ?(am|pm)\b")
                 or take(r"\bat (\d{1,2})(?:[:.](\d{2}))?(?: o'?clock)?()\b")
                 or take(r"\b(\d{1,2}):(\d{2})()\b"))
        if found:
            hour, minute, half = int(found[1]), int(found[2] or 0), found[3]
            part = take(r"\bin the (morning|afternoon|evening)\b|\bat night\b")
            if part:
                default_time = part[1] or "night"
            if not half and default_time:
                half = "am" if default_time == "morning" else "pm"
            if hour > 23 or minute > 59 or (half and not 1 <= hour <= 12):
                raise ValueError("That time does not exist.")
            if half:
                hour = hour % 12 + (12 if half == "pm" else 0)
            elif 1 <= hour <= 12:
                if day in (None, now.date()):
                    # Choose whichever of morning or evening comes next.
                    options = [h for h in (hour % 12, hour % 12 + 12) if (h, minute) > (now.hour, now.minute)]
                    hour = options[0] if options else hour
                elif hour <= 6:
                    hour += 12
            clock = (hour, minute)

    if clock is None:
        part = take(r"\bin the (morning|afternoon|evening)\b|\bat night\b")
        if part:
            default_time = part[1] or "night"
        if default_time:
            clock = ({"morning": 9, "afternoon": 14, "evening": 18, "night": 20}[default_time], 0)
    return day, clock, None, " ".join(text.split())


def _title(text: str) -> str:
    text = CREATE.sub("", text).strip(" ,")
    text = re.sub(r"\b(?:to|in|on) (?:my |the )?calendar\b", "", text).strip(" ,")
    text = re.sub(r"^(?:(?:to|about|that|for|called|named|of)\b ?)+", "", text)
    text = re.sub(r"(?: (?:on|at|for|by))+$", "", text).strip(" ,")
    return text[:1].upper() + text[1:120]


def _spoken(moment: datetime) -> str:
    today = datetime.now().date()
    if moment.date() == today:
        day = "today"
    elif moment.date() == today + timedelta(days=1):
        day = "tomorrow"
    else:
        day = f"on {moment.strftime('%A')} {moment.day} {moment.strftime('%B')}"
    return f"{day} at {moment.strftime('%I:%M %p').lstrip('0')}"


def _upcoming() -> list[dict]:
    return list_events(datetime.now().strftime(FORMAT))


def _create(title: str, day, clock, exact) -> str:
    global _pending
    now = datetime.now()
    waiting = {"title": title, "day": day, "clock": clock, "exact": exact, "at": time.monotonic()}
    if not title:
        _pending = waiting
        return "What should I remind you about?"
    if exact is None:
        if clock is None:
            _pending = waiting
            return f"What time should I set for {title}?"
        exact = datetime.combine(day or now.date(), datetime.min.time()).replace(hour=clock[0], minute=clock[1])
        if day is None and exact <= now:
            exact += timedelta(days=1)
    if exact <= now - timedelta(minutes=1):
        _pending = {**waiting, "day": None, "clock": None, "exact": None}
        return "That time has already passed. What time should I use instead?"
    # Round up so that "in 1 minute" is never early.
    if exact.second or exact.microsecond:
        exact = (exact + timedelta(minutes=1)).replace(second=0, microsecond=0)
    add_event(title, exact.strftime(FORMAT))
    _pending = None
    return f"Done. I will remind you about {title} {_spoken(exact)}."


def detect_reminder(message: str) -> dict | None:
    """Return a reminder command, or None if the message is about something else."""
    global _pending
    text = _normalise(message)
    waiting, _pending = _pending, None
    if waiting and time.monotonic() - waiting["at"] > PENDING_SECONDS:
        waiting = None

    if CREATE.match(text):
        return {"action": "reminder_add", "target": text}

    if re.match(r"^(?:what(?:'s| is| are)?|show|list|read|tell me|do i have)\b.*\b(?:reminders?|(?:upcoming )?events?|calendar|schedule)(?: (?:for )?(?:today|tomorrow))?$", text) and re.search(r"\b(?:my|i have|upcoming)\b", text):
        return {"action": "reminder_list", "target": text}

    remove = (re.match(r"^(?:delete|cancel|remove) (?:the |my )?(?:reminder|event)(?: (?:for|about|called|to))? (.+)$", text)
              or re.match(r"^(?:delete|cancel|remove) (?:the |my )?(.+?) (?:reminder|event)$", text))
    if remove:
        return {"action": "reminder_delete", "target": remove[1]}

    if waiting:
        if text in ("cancel", "never mind", "nevermind", "stop", "forget it"):
            return {"action": "reminder_cancel", "target": ""}
        answer = f"at {text}" if re.match(r"\d{1,2}(?:[:.]\d{2})?(?: o'?clock)?$", text) else text
        try:
            day, clock, exact, rest = parse_when(answer, datetime.now())
        except ValueError:
            day = clock = exact = None
            rest = text
        if not waiting["title"] and not text.startswith(("open ", "what ", "search ")):
            return {"action": "reminder_answer", "target": "", "data": {**waiting, "title": _title(rest), "day": day or waiting["day"], "clock": clock or waiting["clock"], "exact": exact or waiting["exact"]}}
        if waiting["title"] and (day or clock or exact) and len(rest.replace("at", "").strip()) < 12:
            return {"action": "reminder_answer", "target": "", "data": {**waiting, "day": day or waiting["day"], "clock": clock, "exact": exact}}
    return None


def run_reminder(command: dict) -> str:
    action, target = command["action"], command["target"]
    if action == "reminder_add":
        try:
            day, clock, exact, rest = parse_when(target, datetime.now())
        except ValueError:
            return "That date or time does not exist. Please say it again."
        return _create(_title(rest), day, clock, exact)
    if action == "reminder_answer":
        data = command["data"]
        return _create(data["title"], data["day"], data["clock"], data["exact"])
    if action == "reminder_cancel":
        return "Okay, I did not set a reminder."
    events = _upcoming()
    if action == "reminder_list":
        wanted = None
        if "today" in target:
            wanted = datetime.now().date()
        elif "tomorrow" in target:
            wanted = datetime.now().date() + timedelta(days=1)
        if wanted:
            events = [e for e in events if datetime.strptime(e["due"], FORMAT).date() == wanted]
        if not events:
            return "You have no upcoming reminders for that time." if wanted else "You have no upcoming reminders."
        lines = [f"{e['title']}, {_spoken(datetime.strptime(e['due'], FORMAT))}." for e in events[:5]]
        intro = f"You have {len(events)} upcoming." + (" Here are the next five." if len(events) > 5 else "")
        return intro + " " + " ".join(lines)
    matches = [e for e in events if target.lower() in e["title"].lower()]
    if not matches:
        return f"I found no upcoming reminder matching {target}."
    if len(matches) > 1:
        return "More than one reminder matches. Please say the full name: " + ", ".join(e["title"] for e in matches[:4]) + "."
    delete_event(matches[0]["id"])
    return f"Cancelled the reminder {matches[0]['title']}."
