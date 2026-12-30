"""Open or bring forward the dashboard window."""
import ctypes
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

TITLE = "A.E.G.I.S."


def _focus_existing() -> bool:
    if sys.platform != "win32":
        return False
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(256)
            kind = ctypes.create_unicode_buffer(64)
            user32.GetWindowTextW(hwnd, title, 256)
            user32.GetClassNameW(hwnd, kind, 64)
            if title.value == TITLE and kind.value.startswith("Chrome_WidgetWin"):
                found.append(hwnd)
        return True

    user32.EnumWindows(visit, 0)
    if not found:
        return False
    if user32.IsIconic(found[0]):
        user32.ShowWindow(found[0], 9)  # restore
    user32.keybd_event(0x12, 0, 0, 0)   # tap ALT so Windows allows the focus change
    user32.keybd_event(0x12, 0, 2, 0)
    # raise above other windows even if Windows refuses the focus change
    for order in (-1, -2):  # topmost, then back to normal
        user32.SetWindowPos(wintypes.HWND(found[0]), wintypes.HWND(order), 0, 0, 0, 0, 0x43)
    user32.SetForegroundWindow(found[0])
    return True


def _browser() -> str | None:
    for base in filter(None, (os.getenv("PROGRAMFILES"), os.getenv("PROGRAMFILES(X86)"), os.getenv("LOCALAPPDATA"))):
        for tail in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
            if (Path(base) / tail).is_file():
                return str(Path(base) / tail)
    return shutil.which("msedge") or shutil.which("chrome")


def show(url: str) -> None:
    if _focus_existing():
        return
    browser = _browser()
    if browser:
        subprocess.Popen([browser, f"--app={url}"])  # app window, no address bar
        for _ in range(32 if sys.platform == "win32" else 0):  # wait up to 8 s for it to appear
            time.sleep(0.25)
            if _focus_existing():
                break
    else:
        webbrowser.open(url)
