"""语音接口占位。

以后接入时：
* ASR：faster-whisper large-v3-turbo（GPU，串行）或 SenseVoice；
* TTS：GPT-SoVITS v4（D:\\Murasame 权重），逐句合成并按情绪换参考音。

核心流程只依赖这里的 Protocol，不直接依赖具体实现。
"""

from __future__ import annotations

from typing import Protocol


class NotConfiguredError(RuntimeError):
    pass


class ASR(Protocol):
    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str: ...


class TTS(Protocol):
    def synthesize(self, text: str, emotion: str) -> bytes | None: ...


class NullASR:
    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        raise NotConfiguredError("ASR 尚未配置")


class NullTTS:
    """未配置语音时静默返回 None，文字流程照常。"""

    def synthesize(self, text: str, emotion: str) -> bytes | None:
        return None
