import asyncio
import threading
import time
import unittest
from unittest.mock import patch

import numpy as np

from app.services import wake_word
from app.services.wake_word import FRAME, WakeWordService, _Framer


class FramerTests(unittest.TestCase):
    def test_16k_audio_is_cut_into_80ms_frames(self):
        framer = _Framer(16000)
        frames = list(framer.push(np.zeros(FRAME * 2 + 100, dtype=np.int16)))
        self.assertEqual(len(frames), 2)
        self.assertTrue(all(len(frame) == FRAME for frame in frames))

    def test_48k_audio_is_resampled_to_16k(self):
        framer = _Framer(48000)
        frames = list(framer.push(np.zeros(FRAME * 3, dtype=np.int16)))  # 80 ms at 48 kHz
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].dtype, np.int16)

    def test_leftover_samples_carry_over(self):
        framer = _Framer(16000)
        self.assertEqual(list(framer.push(np.zeros(1000, dtype=np.int16))), [])
        self.assertEqual(len(list(framer.push(np.zeros(1000, dtype=np.int16)))), 1)


class ScoreTests(unittest.TestCase):
    def test_threshold_and_cooldown(self):
        service = WakeWordService()
        self.assertFalse(service.handle_scores({"hey_jarvis": 0.2}, now=10))
        self.assertTrue(service.handle_scores({"hey_jarvis": 0.9}, now=11))
        self.assertFalse(service.handle_scores({"hey_jarvis": 0.95}, now=11.5))  # still cooling down
        self.assertTrue(service.handle_scores({"hey_jarvis": 0.95}, now=20))
        self.assertEqual(service.seq, 2)
        self.assertFalse(service.handle_scores({}, now=99))


class FakeModel:
    def __init__(self):
        self.calls = 0
        self.reset_calls = 0

    def predict(self, frame):
        self.calls += 1
        return {"hey_jarvis_v0.1": 0.9 if self.calls == 3 else 0.01}

    def reset(self):
        self.reset_calls += 1


def fake_microphone(blocks=10, rate=16000):
    def factory(on_block):
        stop = threading.Event()

        def feed():
            for _ in range(blocks):
                if stop.is_set():
                    return
                on_block(np.zeros(FRAME, dtype=np.int16), rate)
                time.sleep(0.005)

        threading.Thread(target=feed, daemon=True).start()

        class Stream:
            closed = False

            def stop(self):
                stop.set()

            def close(self):
                Stream.closed = True

        return Stream()
    return factory


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_detection_wakes_a_waiting_client(self):
        model = FakeModel()
        service = WakeWordService(lambda: model, fake_microphone())
        service.start()
        try:
            result = await service.wait_for_wake(0, timeout=3)
        finally:
            service.stop()
        self.assertTrue(result["woke"])
        self.assertEqual(result["seq"], 1)
        self.assertEqual(model.reset_calls, 1)
        self.assertFalse(service.running)

    async def test_wait_times_out_quietly(self):
        service = WakeWordService(lambda: FakeModel(), fake_microphone(blocks=0))
        service.start()
        try:
            result = await service.wait_for_wake(0, timeout=0.3)
        finally:
            service.stop()
        self.assertFalse(result["woke"])

    async def test_paused_service_ignores_audio(self):
        model = FakeModel()
        service = WakeWordService(lambda: model, fake_microphone())
        service.set_paused(True)
        service.start()
        await asyncio.sleep(0.4)
        service.stop()
        self.assertEqual(model.calls, 0)
        self.assertEqual(service.seq, 0)

    async def test_missing_packages_are_explained(self):
        def missing():
            raise ImportError("No module named openwakeword")

        service = WakeWordService(missing, fake_microphone())
        service.start()
        await asyncio.sleep(0.3)
        self.assertIn("pip install openwakeword sounddevice", service.status()["error"])
        self.assertFalse(service.status()["running"])

    async def test_microphone_failure_is_explained(self):
        def broken(on_block):
            raise OSError("No input device")

        service = WakeWordService(lambda: FakeModel(), broken)
        service.start()
        await asyncio.sleep(0.3)
        self.assertIn("microphone", service.status()["error"])

    async def test_stop_closes_the_microphone(self):
        service = WakeWordService(lambda: FakeModel(), fake_microphone(blocks=1000))
        service.start()
        await asyncio.sleep(0.2)
        self.assertTrue(service.status()["listening"])
        service.stop()
        self.assertFalse(service.status()["listening"])

    async def test_microphone_closes_when_no_dashboard_is_connected(self):
        with patch.object(wake_word, "IDLE_STOP_SECONDS", 0.2):
            service = WakeWordService(lambda: FakeModel(), fake_microphone(blocks=1000))
            service.start()
            await asyncio.sleep(1.0)
        self.assertFalse(service.running)
        self.assertIn("no dashboard", service.status()["error"])

    async def test_polling_keeps_the_microphone_open(self):
        with patch.object(wake_word, "IDLE_STOP_SECONDS", 0.5):
            service = WakeWordService(lambda: FakeModel(), fake_microphone(blocks=1000))
            service.start()
            await service.wait_for_wake(10, timeout=1.2)  # a dashboard is polling
            still_running = service.running
            service.stop()
        self.assertTrue(still_running)

    async def test_disabled_by_setting(self):
        from types import SimpleNamespace
        off = SimpleNamespace(**{**wake_word.settings.__dict__, "wake_enabled": False})
        with patch.object(wake_word, "settings", off):
            service = WakeWordService(lambda: FakeModel(), fake_microphone())
            service.start()
        self.assertIn("WAKE_ENABLED", service.status()["error"])
        self.assertFalse(service.running)


if __name__ == "__main__":
    unittest.main()
