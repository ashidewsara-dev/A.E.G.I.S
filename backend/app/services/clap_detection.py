"""Double-clap detector. Pure signal processing: audio stays in memory and is discarded."""
from dataclasses import dataclass
import numpy as np

SAMPLE_RATE = 16000
FRAME = 160  # 10 ms


@dataclass
class ClapConfig:
    sensitivity: float = 0.5      # 0 = only very loud claps, 1 = soft claps
    min_interval: float = 0.15
    max_interval: float = 0.8
    noise_filter: bool = True
    max_clap_length: float = 0.12  # a clap dies away quickly
    confirm_delay: float = 0.35    # wait for a third bang before accepting
    cooldown: float = 3.0

    @property
    def threshold(self) -> float:
        return 0.45 - 0.40 * min(max(self.sensitivity, 0.0), 1.0)  # peak, full scale = 1


class DoubleClapDetector:
    def __init__(self, config: ClapConfig | None = None):
        self.config = config or ClapConfig()
        self.reset()

    def reset(self):
        self.time = 0.0
        self.floor = 0.005
        self.rest = np.empty(0, dtype=np.float32)
        self.sound = None          # (start time, peak rms, high-frequency ratio)
        self.claps: list[float] = []
        self.blocked_until = 0.0

    def process(self, samples: np.ndarray) -> bool:
        """Feed mono float samples in [-1, 1]. True when a double clap is confirmed."""
        data = np.concatenate([self.rest, samples.astype(np.float32)])
        usable = len(data) // FRAME * FRAME
        self.rest = data[usable:]
        fired = False
        for frame in data[:usable].reshape(-1, FRAME):
            fired = self._frame(frame) or fired
        return fired

    def _frame(self, frame: np.ndarray) -> bool:
        cfg = self.config
        self.time += FRAME / SAMPLE_RATE
        rms = float(np.sqrt(np.mean(frame * frame)))
        peak = float(np.max(np.abs(frame)))

        if self.sound is None:
            if peak >= cfg.threshold and rms > self.floor * 4:
                diff = np.diff(frame)
                ratio = float(np.sqrt(np.mean(diff * diff))) / (rms + 1e-9)
                self.sound = (self.time, rms, ratio)
            else:
                self.floor = 0.95 * self.floor + 0.05 * rms
        else:
            start, top, ratio = self.sound
            top = max(top, rms)
            length = self.time - start
            if rms < max(top * 0.25, self.floor * 2):
                self.sound = None
                # Claps are broadband; thumps and hums have little high-frequency energy.
                if length <= cfg.max_clap_length and (not cfg.noise_filter or ratio >= 0.45):
                    self._clap(start)
                else:
                    self.claps = []
            else:
                self.sound = (start, top, ratio)
                if length > 0.5:  # continuous noise: absorb it into the floor
                    self.floor = max(self.floor, rms)
                    self.sound = None
                    self.claps = []

        if len(self.claps) == 2 and self.sound is None and self.time - self.claps[1] >= cfg.confirm_delay:
            self.claps = []
            self.blocked_until = self.time + cfg.cooldown
            return True
        if len(self.claps) == 1 and self.time - self.claps[0] > cfg.max_interval:
            self.claps = []
        return False

    def _clap(self, at: float):
        cfg = self.config
        if at < self.blocked_until:
            return
        if len(self.claps) == 2:  # three or more: applause, hammering, etc.
            self.claps = []
            self.blocked_until = at + 1.5
            return
        if self.claps:
            gap = at - self.claps[0]
            if gap < cfg.min_interval:
                return  # echo of the first clap
            if gap > cfg.max_interval:
                self.claps = []
        self.claps.append(at)
