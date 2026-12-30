"""Interruptible offline speech using Windows SAPI 5 on a dedicated thread."""
import queue
import sys
import threading
from typing import Callable


class Speaker:
    def __init__(self):
        self.queue: queue.Queue = queue.Queue()
        self.generation = 0  # bumped by stop(); older sentences are dropped
        self.busy = threading.Event()
        self.available = False
        self.voices: list[str] = []
        self.on_idle: Callable[[], None] = lambda: None
        self.on_start: Callable[[], None] = lambda: None
        self.thread: threading.Thread | None = None
        self.ready = threading.Event()

    def start(self):
        if self.thread:
            return
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.ready.wait(5)

    def say(self, text: str, voice: str = "", rate: int = 1, volume: int = 90) -> bool:
        if not self.available:
            return False
        self.busy.set()
        self.queue.put((self.generation, text, voice, rate, volume))
        return True

    def stop(self):
        self.generation += 1
        while not self.queue.empty():
            try:
                self.queue.get_nowait()
            except queue.Empty:
                break

    def _run(self):
        try:
            if sys.platform != "win32":
                return
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            sapi = win32com.client.Dispatch("SAPI.SpVoice")
            tokens = [sapi.GetVoices().Item(i) for i in range(sapi.GetVoices().Count)]
            self.voices = [t.GetDescription() for t in tokens]
            male = next((i for i, n in enumerate(self.voices)
                         if any(k in n for k in ("David", "Mark", "George"))), 0)
            self.available = bool(tokens)
        except Exception:
            return
        finally:
            self.ready.set()
        while True:
            generation, text, voice, rate, volume = self.queue.get()
            if generation == self.generation:
                try:
                    sapi.Voice = tokens[self.voices.index(voice) if voice in self.voices else male]
                    sapi.Rate, sapi.Volume = rate, volume
                    self.on_start()
                    sapi.Speak(text, 1 | 16)  # async, plain text (no XML parsing)
                    while not sapi.WaitUntilDone(80):
                        if generation != self.generation:
                            sapi.Speak("", 1 | 2)  # purge
                            break
                except Exception:
                    pass
            if self.queue.empty():
                self.busy.clear()
                self.on_idle()


speaker = Speaker()
