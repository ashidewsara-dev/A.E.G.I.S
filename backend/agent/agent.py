"""Lightweight background service: starts the backend and listens for a double clap.

Audio is analysed in memory on this laptop and never saved or uploaded.
"""
import logging
import queue
import socket
import subprocess
import sys
import threading
import time

import httpx

from app.core.config import BACKEND_DIR, config
from app.core.security import api_token
from app.services.clap_detection import ClapConfig, DoubleClapDetector, SAMPLE_RATE
from app.services.speech_to_text import device_arg
from . import window

LOCK_PORT = config.port + 1
URL = f"http://{config.host}:{config.port}"
log = logging.getLogger("aegis.agent")


def single_instance() -> socket.socket | None:
    lock = socket.socket()
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        lock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
        lock.listen()
    except OSError:
        return None
    return lock


def serve_show_requests(lock: socket.socket, stop: threading.Event):
    """A second launch (desktop shortcut) asks us to show the dashboard."""
    while not stop.is_set():
        try:
            connection, _ = lock.accept()
            with connection:
                connection.settimeout(1)
                message = connection.recv(16)
            if message == b"show":
                window.show(URL)
            elif message == b"quit":
                stop.set()
        except OSError:
            pass


def ensure_server(client: httpx.Client, child: list) -> bool:
    try:
        return client.get("/health").json().get("app") == "aegis"
    except (httpx.HTTPError, ValueError):
        if not child or child[0].poll() is not None:
            python = sys.executable.replace("pythonw.exe", "python.exe")
            config.data_dir.mkdir(parents=True, exist_ok=True)
            output = open(config.data_dir / "server.log", "a", encoding="utf-8")
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            child[:] = [subprocess.Popen(
                [python, "-m", "uvicorn", "app.main:app", "--host", config.host, "--port", str(config.port)],
                cwd=BACKEND_DIR, stdout=output, stderr=output, creationflags=flags)]
        return False


class Microphone:
    def __init__(self):
        self.blocks: queue.Queue = queue.Queue(maxsize=100)
        self.stream = None
        self.device = None
        self.error = ""

    def _callback(self, data, *_):
        try:
            self.blocks.put_nowait(data[:, 0].copy())
        except queue.Full:
            pass

    def open(self, device: str):
        if self.stream and device == self.device and self.stream.active:
            return
        self.close()
        try:
            import sounddevice as sd
            self.stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                         blocksize=320, device=device_arg(device), callback=self._callback)
            self.stream.start()
            self.device, self.error = device, ""
        except Exception as error:  # retried on the next heartbeat
            message = f"Microphone unavailable: {error}"[:200]
            if message != self.error:
                log.warning(message)
            self.stream, self.error = None, message

    def close(self):
        if self.stream:
            try:
                self.stream.close()
            except Exception:
                pass
        self.stream = None


def run():
    config.data_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=config.data_dir / "agent.log", level=logging.INFO,
                        format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # no line per heartbeat
    lock = single_instance()
    if not lock:
        try:
            with socket.create_connection(("127.0.0.1", LOCK_PORT), 2) as peer:
                peer.sendall(b"quit" if "--quit" in sys.argv else b"show")
        except OSError:
            pass
        return
    if "--quit" in sys.argv:
        return
    stop = threading.Event()
    threading.Thread(target=serve_show_requests, args=(lock, stop), daemon=True).start()
    client = httpx.Client(base_url=URL, timeout=5, trust_env=False, headers={"X-Aegis-Token": api_token()})
    microphone, detector, child = Microphone(), DoubleClapDetector(), []
    next_beat, first = 0.0, True
    try:
        while not stop.is_set():
            if time.monotonic() >= next_beat:
                next_beat = time.monotonic() + 3
                if ensure_server(client, child):
                    try:
                        s = client.post("/api/activation/heartbeat", json={
                            "microphone": bool(microphone.stream), "message": microphone.error}).json()
                        detector.config = ClapConfig(s["sensitivity"], s["minimum_interval"],
                                                     s["maximum_interval"], s["noise_filter"])
                        if s["enabled"] or s["testing"]:
                            microphone.open(s["microphone_device"])
                        else:
                            microphone.close()
                        if first:
                            first = False
                            if "--show" in sys.argv or client.get("/api/settings").json()["open_on_start"]:
                                window.show(URL)
                    except (httpx.HTTPError, ValueError, KeyError) as error:
                        log.warning("Heartbeat failed: %s", error)
                else:
                    next_beat = time.monotonic() + 1
            try:
                block = microphone.blocks.get(timeout=0.2)
            except queue.Empty:
                continue
            if detector.process(block):
                log.info("Double clap detected")
                try:
                    if client.post("/api/activation/trigger").json()["action"] == "open":
                        window.show(URL)
                except (httpx.HTTPError, ValueError, KeyError) as error:
                    log.warning("Activation failed: %s", error)
    except KeyboardInterrupt:
        pass
    finally:
        microphone.close()
        if child and child[0].poll() is None:
            child[0].terminate()
