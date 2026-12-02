
import subprocess
import webbrowser

from urllib.parse import urlparse


# Only applications explicitly listed here can be launched.
ALLOWED_APPS = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "file_explorer": ["explorer.exe"],
    "paint": ["mspaint.exe"],
    "task_manager": ["taskmgr.exe"],
}


def open_application(app_name: str) -> dict:
    """Launch an approved Windows application."""

    app_key = app_name.strip().lower().replace(" ", "_")

    command = ALLOWED_APPS.get(app_key)

    if command is None:
        raise ValueError(
            f"Application '{app_name}' is not in the approved list."
        )

    try:
        subprocess.Popen(command, shell=False)

        return {
            "success": True,
            "action": "open_app",
            "target": app_key,
            "message": f"Successfully opened {app_key.replace('_', ' ')}."
        }

    except OSError as error:
        raise RuntimeError(
            f"Could not open {app_key}: {error}"
        ) from error


def open_website(url: str) -> dict:
    """Open a valid HTTP or HTTPS website."""

    parsed_url = urlparse(url.strip())

    if parsed_url.scheme not in ("http", "https"):
        raise ValueError("Only HTTP and HTTPS websites are permitted.")

    if not parsed_url.netloc:
        raise ValueError("Please provide a valid website address.")

    try:
        opened = webbrowser.open(
            url.strip(),
            new=2,
            autoraise=True
        )

        if not opened:
            raise RuntimeError("The browser could not open the website.")

        return {
            "success": True,
            "action": "open_website",
            "target": url,
            "message": f"Successfully opened {url}."
        }

    except webbrowser.Error as error:
        raise RuntimeError(
            f"Could not open website: {error}"
        ) from error
