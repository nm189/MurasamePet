"""音频播放与口型包络。

* 有 sounddevice 就用它；没有就退回 Windows 自带的 winsound；都没有则静音。
* 包络按 20ms 一帧算 RMS，供 Live2D 的 ParamMouthOpenY 使用。
"""

from __future__ import annotations

import io
import math
import sys
import time
import wave
from array import array
from typing import Protocol

FRAME_MS = 20


class AudioError(RuntimeError):
    pass


def wav_info(data: bytes) -> tuple[int, int, int]:
    """返回 (采样率, 声道数, 时长秒)。"""

    with wave.open(io.BytesIO(data), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        frames = handle.getnframes()
    return rate, channels, frames / rate if rate else 0.0


def envelope(data: bytes, frame_ms: int = FRAME_MS) -> list[float]:
    """逐帧 RMS，归一化到 0-1。"""

    with wave.open(io.BytesIO(data), "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        raw = handle.readframes(handle.getnframes())
    if width != 2:
        raise AudioError("只支持 16-bit PCM 的 wav")

    samples = array("h")
    samples.frombytes(raw)
    if sys.byteorder == "big":
        samples.byteswap()
    if channels > 1:
        samples = samples[::channels]

    step = max(1, int(rate * frame_ms / 1000))
    levels: list[float] = []
    for start in range(0, len(samples), step):
        chunk = samples[start:start + step]
        if not chunk:
            continue
        rms = math.sqrt(sum(value * value for value in chunk) / len(chunk)) / 32768
        levels.append(min(1.0, rms))
    return levels


class Player(Protocol):
    def play(self, wav: bytes) -> None: ...

    def stop(self) -> None: ...


class NullPlayer:
    """不发声，只记录，用于测试和无音频环境。"""

    def __init__(self) -> None:
        self.played: list[int] = []

    def play(self, wav: bytes) -> None:
        self.played.append(len(wav))

    def stop(self) -> None:
        pass


class SoundDevicePlayer:
    def __init__(self) -> None:
        import sounddevice  # 延迟导入，未安装时不影响核心

        self._sd = sounddevice

    def play(self, wav: bytes) -> None:
        import numpy as np

        with wave.open(io.BytesIO(wav), "rb") as handle:
            channels = handle.getnchannels()
            rate = handle.getframerate()
            raw = handle.readframes(handle.getnframes())
        samples = np.frombuffer(raw, dtype=np.int16)
        if channels > 1:
            samples = samples[::channels]
        self._sd.play(samples, samplerate=rate)
        self._sd.wait()

    def stop(self) -> None:
        self._sd.stop()


class WinsoundPlayer:
    def __init__(self) -> None:
        import winsound

        self._winsound = winsound

    def play(self, wav: bytes) -> None:
        self._winsound.PlaySound(wav, self._winsound.SND_MEMORY)

    def stop(self) -> None:
        self._winsound.PlaySound(None, 0)


def make_player() -> Player:
    try:
        return SoundDevicePlayer()
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            return WinsoundPlayer()
        except Exception:
            pass
    return NullPlayer()
