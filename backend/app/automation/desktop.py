
"""Safe Windows desktop and browser automation."""

import os
import subprocess
import time
import ctypes
from pathlib import Path
import webbrowser
from urllib.parse import urlparse


ALLOWED_APPS = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "file_explorer": ["explorer.exe"],
    "paint": ["mspaint.exe"],
    "task_manager": ["taskmgr.exe"],
    "snipping_tool": ["snippingtool.exe"],
}


def _find_chrome() -> str | None:
    """Find the installed Google Chrome executable."""

    possible_paths = [
        Path(os.environ.get("PROGRAMFILES", "C:/Program Files"))
        / "Google/Chrome/Application/chrome.exe",

        Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)"))
        / "Google/Chrome/Application/chrome.exe",

        Path(os.environ.get("LOCALAPPDATA", ""))
        / "Google/Chrome/Application/chrome.exe",
    ]

    for path in possible_paths:
        if path.is_file():
            return str(path)

    return None


def _find_vscode() -> str | None:
    """Find the installed Visual Studio Code executable."""
    for base, folder in (
        (os.environ.get("LOCALAPPDATA", ""), "Programs/Microsoft VS Code"),
        (os.environ.get("PROGRAMFILES", "C:/Program Files"), "Microsoft VS Code"),
    ):
        path = Path(base) / folder / "Code.exe"
        if base and path.is_file():
            return str(path)
    return None


def _focus_application(process: subprocess.Popen) -> None:
    """Try to bring the launched application's window to the foreground."""

    if os.name != "nt":
        return

    user32 = ctypes.windll.user32
    target_pid = process.pid
    found_window = False

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def callback(hwnd, _):
        nonlocal found_window

        if not user32.IsWindowVisible(hwnd):
            return True

        window_pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(
            hwnd,
            ctypes.byref(window_pid)
        )

        if window_pid.value == target_pid:
            user32.ShowWindow(hwnd, 9)  # Restore window
            user32.SetForegroundWindow(hwnd)
            found_window = True
            return False

        return True

    # Give Windows time to create the application window.
    for _ in range(15):
        user32.EnumWindows(callback, 0)

        if found_window:
            break

        time.sleep(0.2)


def open_application(app_name: str) -> dict:
    """Launch an approved Windows application."""

    app_key = app_name.strip().lower().replace(" ", "_")
    command = ALLOWED_APPS.get(app_key)

    if app_key == "vscode":
        path = _find_vscode()
        if not path:
            raise RuntimeError("Visual Studio Code was not found on this computer.")
        command = [path]

    if command is None:
        raise ValueError(
            f"Application '{app_name}' is not in the approved list."
        )

    try:
        process = subprocess.Popen(command, shell=False)

        _focus_application(process)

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
    """Open a website in Google Chrome."""

    clean_url = url.strip()
    parsed_url = urlparse(clean_url)

    if parsed_url.scheme.lower() not in ("http", "https"):
        raise ValueError("Only HTTP and HTTPS websites are permitted.")

    if not parsed_url.hostname:
        raise ValueError("Please provide a valid website address.")

    if parsed_url.username or parsed_url.password:
        raise ValueError("Website addresses containing credentials are not permitted.")

    chrome_path = _find_chrome()

    if not chrome_path:
        raise RuntimeError(
            "Google Chrome was not found. Please install Chrome first."
        )

    try:
        process = subprocess.Popen(
            [chrome_path, "--new-window", clean_url],
            shell=False,
        )

        _focus_application(process)

        return {
            "success": True,
            "action": "open_website",
            "target": clean_url,
            "browser": "Google Chrome",
            "message": f"Successfully opened {clean_url} in Google Chrome."
        }

    except OSError as error:
        raise RuntimeError(
            f"Could not open website in Chrome: {error}"
        ) from error
