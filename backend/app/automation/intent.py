
"""Recognise approved desktop and web automation commands."""

import re
from urllib.parse import quote, urlparse


APP_ALIASES = {
    "notepad": "notepad",
    "vs code": "vscode",
    "vscode": "vscode",
    "visual studio code": "vscode",
    "calculator": "calculator",
    "calc": "calculator",
    "paint": "paint",
    "file explorer": "file_explorer",
    "explorer": "file_explorer",
    "task manager": "task_manager",
    "snipping tool": "snipping_tool",
}

WEBSITE_ALIASES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "stackoverflow": "https://stackoverflow.com",
    "stack overflow": "https://stackoverflow.com",
    "gmail": "https://mail.google.com",
    "chatgpt": "https://chatgpt.com",
    "reddit": "https://www.reddit.com",
    "whatsapp": "https://web.whatsapp.com",
    "facebook": "https://www.facebook.com",
    "linkedin": "https://www.linkedin.com",
    "google drive": "https://drive.google.com",
    "google maps": "https://maps.google.com",
}


def detect_intent(message: str) -> dict | None:
    """Return an approved automation action, or None for normal chat."""

    text = re.sub(r"\s+", " ", message.strip().lower())
    text = text.rstrip(" .!?")

    # Search Google or YouTube.
    search_match = re.match(
        r"^(?:please\s+)?search\s+(google|youtube)\s+for\s+(.+)$",
        text,
    )

    if search_match:
        platform = search_match.group(1)
        query = search_match.group(2).strip()

        if not query:
            return None

        if platform == "google":
            url = "https://www.google.com/search?q=" + quote(query)
        else:
            url = "https://www.youtube.com/results?search_query=" + quote(query)

        return {
            "action": "open_website",
            "target": url,
        }

    # Direct open commands.
    match = re.match(
        r"^(?:please\s+)?(?:open|launch|start)\s+(.+)$",
        text,
    )

    if not match:
        return None

    target = match.group(1).strip()

    if target in APP_ALIASES:
        return {
            "action": "open_app",
            "target": APP_ALIASES[target],
        }

    if target in WEBSITE_ALIASES:
        return {
            "action": "open_website",
            "target": WEBSITE_ALIASES[target],
        }

    # Allow explicitly supplied HTTP/HTTPS website URLs.
    if target.startswith(("http://", "https://")):
        parsed = urlparse(target)

        if parsed.hostname and not parsed.username and not parsed.password:
            return {
                "action": "open_website",
                "target": target,
            }

    return None
