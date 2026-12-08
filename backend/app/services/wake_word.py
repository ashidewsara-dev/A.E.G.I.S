"""Offline wake word ("Hey Jarvis") that listens in the backend.

The microphone is opened only while the dashboard's wake word switch is on,
and no audio leaves the computer: openWakeWord runs locally. When the phrase
is heard the dashboard is told through a long-poll request, and it then starts
the normal speech recognition for the actual request.

If openWakeWord or sounddevice is not installed the service reports why, and
the dashboard falls back to spotting the name in the speech transcript.
"""

from __future__ import annotations

import asyncio
import queue
import threading
import time
from typing import Any, Callable, Iterator

from app.core.config import settings

TARGET_RATE = 16000
# The microphone closes by itself if no dashboard has asked about the wake word
# for this long (for example the browser tab was closed).
IDLE_STOP_SECONDS = 45
FRAME = 1280  # 80 ms, the frame size openWakeWord expects


class _Framer:
    """Turn microphone blocks at any sample rate into 80 ms frames at 16 kHz."""

    def __init__(self, source_rate: int):
        import numpy as np

        self._np = np
        self.rate = int(source_rate)
        self._buffer = np.zeros(0, dtype=np.int16)

    def push(self, block) -> Iterator[Any]:
        np = self._np
        samples = np.asarray(block).reshape(-1)
        if samples.dtype != np.int16:
            samples = samples.astype(np.int16)
        if self.rate != TARGET_RATE and samples.size:
            target = max(1, int(round(samples.size * TARGET_RATE / self.rate)))
            positions = np.linspace(0, samples.size - 1, target)
            samples = np.interp(positions, np.arange(samples.size), samples).astype(np.int16)
        self._buffer = np.concatenate([self._buffer, samples])
        while self._buffer.size >= FRAME:
            frame, self._buffer = self._buffer[:FRAME], self._buffer[FRAME:]
            yield frame


def _load_openwakeword():
    """Load the openWakeWord model, downloading it the first time."""
    from openwakeword.model import Model  # type: ignore

    target = settings.wake_model_path or settings.wake_model

    def build():
        return Model(wakeword_models=[target], inference_framework="onnx")

    try:
        return build()
    except Exception:
        # Pre-trained models are downloaded on first use.
        from openwakeword import utils  # type: ignore

        utils.download_models()
        return build()


def _open_microphone(on_block: Callable[[Any, int], None]):
    """Open the default microphone and call on_block(samples, sample_rate)."""
    import sounddevice as sd  # type: ignore

    device: Any = settings.wake_input_device or None
    if isinstance(device, str) and device.isdigit():
        device = int(device)

    def callback(indata, frames, time_info, status):  # noqa: ARG001
        on_block(indata.copy(), rate)

    rate = TARGET_RATE
    try:
        stream = sd.InputStream(
            samplerate=TARGET_RATE, channels=1, dtype="int16",
            blocksize=FRAME, device=device, callback=callback,
        )
    except Exception:
        # Some microphones refuse 16 kHz. Use their own rate and resample.
        info = sd.query_devices(device, "input")
        rate = int(info["default_samplerate"])
        stream = sd.InputStream(
            samplerate=rate, channels=1, dtype="int16",
            blocksize=int(rate * 0.08), device=device, callback=callback,
        )
    stream.start()
    return stream


class WakeWordService:
    def __init__(
        self,
        model_factory: Callable[[], Any] | None = None,
        microphone_factory: Callable[[Callable[[Any, int], None]], Any] | None = None,
    ):
        self._model_factory = model_factory or _load_openwakeword
        self._microphone_factory = microphone_factory or _open_microphone
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._paused = False
        self.seq = 0
        self.last_score = 0.0
        self.last_at = 0.0
        self.running = False
        self.listening = False
        self.error = ""
        self._last_touch = time.monotonic()
        self.model_name = settings.wake_model_path or settings.wake_model

    # ---- control ---------------------------------------------------------
    def enable(self, on: bool) -> dict[str, Any]:
        if on:
            self.start()
        else:
            self.stop()
        return self.status()

    def start(self) -> None:
        if not settings.wake_enabled:
            self.error = "The wake word is turned off by WAKE_ENABLED in the .env file."
            return
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self.error = ""
            self._last_touch = time.monotonic()
            self._thread = threading.Thread(target=self._run, name="wake-word", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=3)
        self.running = False
        self.listening = False

    def set_paused(self, paused: bool) -> None:
        """Ignore the microphone while A.E.G.I.S. itself is speaking."""
        self._paused = bool(paused)

    def status(self) -> dict[str, Any]:
        return {
            "enabled": settings.wake_enabled,
            "running": self.running,
            "listening": self.listening and not self._paused,
            "model": self.model_name,
            "phrase": "Hey Jarvis" if self.model_name == "hey_jarvis" else self.model_name,
            "threshold": settings.wake_threshold,
            "seq": self.seq,
            "error": self.error,
            "engine": "openwakeword",
        }

    # ---- detection -------------------------------------------------------
    def handle_scores(self, scores: dict[str, float], now: float | None = None) -> bool:
        """Record a detection when a score passes the threshold. Returns True if so."""
        if not scores:
            return False
        now = time.monotonic() if now is None else now
        score = max(float(value) for value in scores.values())
        if score < settings.wake_threshold:
            return False
        if self.last_at and now - self.last_at < settings.wake_cooldown_seconds:
            return False
        self.seq += 1
        self.last_score = score
        self.last_at = now
        return True

    async def wait_for_wake(self, since: int, timeout: float = 25.0) -> dict[str, Any]:
        """Long-poll: return as soon as a new detection happens after `since`."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max(0.0, timeout)
        while True:
            self._last_touch = time.monotonic()
            if self.seq > since:
                return {"woke": True, "seq": self.seq, "score": round(self.last_score, 3)}
            if loop.time() >= deadline or not self.running:
                return {"woke": False, "seq": self.seq, "running": self.running}
            await asyncio.sleep(0.1)

    # ---- worker thread ---------------------------------------------------
    def _run(self) -> None:
        self.running = True
        blocks: queue.Queue = queue.Queue(maxsize=200)
        stream = None
        try:
            try:
                model = self._model_factory()
            except ImportError:
                self.error = (
                    "Wake word packages are missing. Run: pip install openwakeword sounddevice"
                )
                return
            except Exception as error:  # download failed, bad model path, ...
                self.error = f"Could not load the wake word model: {error}"
                return

            def on_block(samples, rate):
                try:
                    blocks.put_nowait((samples, rate))
                except queue.Full:
                    pass  # drop audio rather than falling behind

            try:
                stream = self._microphone_factory(on_block)
            except ImportError:
                self.error = (
                    "Wake word packages are missing. Run: pip install openwakeword sounddevice"
                )
                return
            except Exception as error:
                self.error = f"Could not open the microphone: {error}"
                return

            self.listening = True
            framer: _Framer | None = None
            while not self._stop.is_set():
                if time.monotonic() - self._last_touch > IDLE_STOP_SECONDS:
                    self.error = "The wake word stopped because no dashboard was connected."
                    break
                try:
                    samples, rate = blocks.get(timeout=0.3)
                except queue.Empty:
                    continue
                if self._paused:
                    continue
                if framer is None or framer.rate != rate:
                    framer = _Framer(rate)
                for frame in framer.push(samples):
                    scores = model.predict(frame)
                    if self.handle_scores(scores) and hasattr(model, "reset"):
                        try:
                            model.reset()
                        except Exception:
                            pass
        except Exception as error:  # never let the thread die silently
            self.error = f"Wake word stopped: {error}"
        finally:
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass
            self.listening = False
            self.running = False


wake_service = WakeWordService()
