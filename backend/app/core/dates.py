"""Small deterministic parser for due dates spoken in commands."""
import re
from datetime import datetime, timedelta

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_TIME = r"(?:\bat\s+(\d{1,2})(?:[:.](\d{2}))?\s*([ap])?\.?(?:m\.?)?(?!\w))"
_BARE = r"(?:\b(\d{1,2})(?:[:.](\d{2}))?\s*([ap])\.?m\.?(?!\w))"


def extract_due(text: str, now: datetime) -> tuple[str, datetime | None]:
    """Return (text without the date phrase, due datetime or None)."""
    day = None
    clock = None

    def cut(match):
        nonlocal text
        text = text[:match.start()] + " " + text[match.end():]

    m = re.search(r"\bin\s+(\d{1,4})\s+(minute|hour|day|week)s?\b", text, re.I)
    if m:
        amount, unit = int(m[1]), m[2].lower() + "s"
        cut(m)
        return _tidy(text), now + timedelta(**{unit: amount})

    for pattern in (_TIME, _BARE):
        m = re.search(pattern, text, re.I)
        if m:
            hour, minute, half = int(m[1]), int(m[2] or 0), (m[3] or "").lower()
            if half == "p" and hour < 12:
                hour += 12
            if half == "a" and hour == 12:
                hour = 0
            if hour < 24 and minute < 60:
                clock = (hour, minute)
                cut(m)
            break

    m = re.search(r"\b(?:(?:by|on|for|due)\s+)?(today|tonight|tomorrow|next week|(?:next\s+)?(?:%s))\b"
                  % "|".join(DAYS), text, re.I)
    if m:
        word = m[1].lower()
        if word in ("today", "tonight"):
            day = now.date()
            if word == "tonight" and not clock:
                clock = (20, 0)
        elif word == "tomorrow":
            day = now.date() + timedelta(days=1)
        elif word == "next week":
            day = now.date() + timedelta(days=7)
        else:
            ahead = (DAYS.index(word.split()[-1]) - now.weekday()) % 7 or 7
            day = now.date() + timedelta(days=ahead)
        cut(m)

    if day is None and clock is None:
        return text.strip(), None
    if day is None:
        due = now.replace(hour=clock[0], minute=clock[1], second=0, microsecond=0)
        if due <= now:
            due += timedelta(days=1)
    else:
        hour, minute = clock or (23, 59)
        due = datetime(day.year, day.month, day.day, hour, minute)
    return _tidy(text), due


def _tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" ,.-")
