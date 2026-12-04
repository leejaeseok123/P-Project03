"""Bounded PCM segmentation using a simple RMS speech gate, not neural VAD."""

import math
import sys
from array import array
from collections import deque
from dataclasses import dataclass

from .config import VoiceSettings

SAMPLE_RATE = 16000
FRAME_SAMPLES = 320  # 20 ms, independent of WebSocket packet boundaries.
FRAME_BYTES = FRAME_SAMPLES * 2


def rms(pcm: bytes) -> float:
    values = array("h", pcm)
    if sys.byteorder != "little":
        values.byteswap()
    return math.sqrt(sum(value * value for value in values) / max(1, len(values))) / 32768


@dataclass(frozen=True)
class Utterance:
    pcm: bytes
    start_sample: int
    end_sample: int
    reason: str


class Segmenter:
    def __init__(self, settings: VoiceSettings):
        self.settings = settings
        self.pending = bytearray()
        self.pre_roll = deque(maxlen=math.ceil(settings.pre_roll_ms / 20))
        self.active = bytearray()
        self.start_sample = 0
        self.position = 0
        self.silent_samples = 0

    def feed(self, pcm: bytes) -> list[Utterance]:
        if len(pcm) % 2:
            raise ValueError("PCM packets must contain whole int16 samples")
        self.pending.extend(pcm)
        segments = []
        while len(self.pending) >= FRAME_BYTES:
            frame = bytes(self.pending[:FRAME_BYTES])
            del self.pending[:FRAME_BYTES]
            segment = self._frame(frame)
            if segment is not None:
                segments.append(segment)
        return segments

    def _frame(self, frame: bytes):
        samples = len(frame) // 2
        speech = rms(frame) >= self.settings.rms_threshold
        if not self.active:
            if not speech:
                self.pre_roll.append(frame)
                self.position += samples
                return None
            prefix = b"".join(self.pre_roll)
            self.start_sample = self.position - len(prefix) // 2
            self.active.extend(prefix)
            self.pre_roll.clear()
        self.active.extend(frame)
        self.position += samples
        self.silent_samples = 0 if speech else self.silent_samples + samples
        if self.silent_samples * 1000 >= self.settings.silence_ms * SAMPLE_RATE:
            return self._finish("silence")
        if len(self.active) * 1000 >= self.settings.max_utterance_ms * SAMPLE_RATE * 2:
            return self._finish("max_duration")
        return None

    def _finish(self, reason: str):
        result = Utterance(bytes(self.active), self.start_sample, self.position, reason)
        self.active.clear()
        self.pre_roll.clear()
        self.silent_samples = 0
        return result

    def flush(self) -> list[Utterance]:
        segments = []
        if self.pending:
            frame = bytes(self.pending)
            self.pending.clear()
            segment = self._frame(frame)
            if segment is not None:
                segments.append(segment)
        if self.active:
            segments.append(self._finish("stop"))
        self.pre_roll.clear()
        return segments
