"""Replaceable speech-to-text. Default: faster-whisper on CPU, fully offline after download."""
import queue
import threading
from typing import Callable
import numpy as np

RATE = 16000


class VoiceError(Exception):
    pass


class Endpointer:
    """Energy-based end-of-utterance detection."""

    def __init__(self, silence: float, maximum: float, wait_for_speech: float = 7.0):
        self.silence, self.maximum, self.wait = silence, maximum, wait_for_speech
        self.time = self.quiet = 0.0
        self.noise = None
        self.spoke = False

    def feed(self, block: np.ndarray) -> bool:
        seconds = len(block) / RATE
        self.time += seconds
        level = float(np.sqrt(np.mean(block * block)))
        if self.noise is None:
            self.noise = min(level, 0.008)
        loud = level > max(0.012, self.noise * 3)
        if loud:
            self.spoke, self.quiet = True, 0.0
        else:
            self.quiet += seconds
            self.noise = 0.9 * self.noise + 0.1 * level
        if self.time >= self.maximum:
            return True
        return self.quiet >= self.silence if self.spoke else self.time >= self.wait


def device_arg(device: str):
    return None if not device else int(device) if device.isdigit() else device


def record(device: str, silence: float, maximum: float, stop: threading.Event,
           on_level: Callable[[float], None]) -> np.ndarray | None:
    try:
        import sounddevice as sd
    except (ImportError, OSError):
        raise VoiceError("Audio library is not available. Install sounddevice.")
    blocks: queue.Queue = queue.Queue()
    end = Endpointer(silence, maximum)
    captured = []
    try:
        with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=1600,
                            device=device_arg(device),
                            callback=lambda data, *_: blocks.put(data[:, 0].copy())):
            while not stop.is_set():
                block = blocks.get(timeout=3)
                captured.append(block)
                on_level(min(1.0, float(np.abs(block).mean()) * 12))
                if end.feed(block):
                    break
    except queue.Empty:
        raise VoiceError("The microphone stopped sending audio.")
    except Exception as error:
        raise VoiceError(f"Microphone problem: {error}")
    if stop.is_set() or not end.spoke:
        return None
    return np.concatenate(captured)


class WhisperSTT:
    def __init__(self):
        self.model = None
        self.name = ""
        self.lock = threading.Lock()

    def load(self, name: str):
        with self.lock:
            if self.model is None or self.name != name:
                try:
                    from faster_whisper import WhisperModel
                except ImportError:
                    raise VoiceError("Speech recognition is not installed (pip install faster-whisper).")
                try:
                    self.model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4)
                except Exception:
                    raise VoiceError("Could not load the speech model. Connect to the internet once to download it.")
                self.name = name

    def transcribe(self, audio: np.ndarray, model: str) -> str:
        self.load(model)
        segments, _ = self.model.transcribe(audio, beam_size=5, vad_filter=True,
                                            initial_prompt="Add a note. Add a task. Show my notes. Open Chrome. Open WhatsApp and send a message.",
                                            language="en" if model.endswith(".en") else None)
        return " ".join(s.text.strip() for s in segments).strip()


engine = WhisperSTT()
