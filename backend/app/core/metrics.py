"""CPU, memory and storage readings using only the standard library."""

import ctypes
import os
import shutil
from pathlib import Path

_last_cpu: tuple[int, int] | None = None


def _cpu_times() -> tuple[int, int]:
    """Return (idle, total) processor time since the computer started."""
    if os.name == "nt":
        from ctypes import wintypes

        idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
        )
        value = lambda t: (t.dwHighDateTime << 32) | t.dwLowDateTime
        return value(idle), value(kernel) + value(user)  # kernel time includes idle
    fields = [int(x) for x in Path("/proc/stat").read_text().split("\n")[0].split()[1:9]]
    return fields[3] + fields[4], sum(fields)


def _memory() -> tuple[int, int]:
    """Return (used, total) bytes of RAM."""
    if os.name == "nt":
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong)
                for name in ("total", "free", "page_total", "page_free",
                             "virtual_total", "virtual_free", "extended")
            ]

        status = Status()
        status.length = ctypes.sizeof(status)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.total - status.free, status.total
    info = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":")
        info[key] = int(value.split()[0]) * 1024
    return info["MemTotal"] - info["MemAvailable"], info["MemTotal"]


def read_metrics() -> dict:
    global _last_cpu
    result: dict = {"cpu": None, "ram": None, "disk": None}
    try:
        now = _cpu_times()
        if _last_cpu and now[1] > _last_cpu[1]:
            busy = 1 - (now[0] - _last_cpu[0]) / (now[1] - _last_cpu[1])
            result["cpu"] = round(max(0.0, min(1.0, busy)) * 100)
        _last_cpu = now
        used, total = _memory()
        result["ram"] = {"used": used, "total": total}
        disk = shutil.disk_usage(Path.home().anchor)
        result["disk"] = {"used": disk.used, "total": disk.total}
    except (OSError, ValueError, KeyError, AttributeError) as error:
        print(f"Could not read system metrics: {error!r}")
    return result
